import hashlib
import io
import os
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import journal, moves
from backend.config import (
    DEFAULT_PHASH_LIMIT,
    AppConfig,
    CleanupConfig,
    DigikamConfig,
    DuplicatesConfig,
    PathsConfig,
    save_config,
)
from backend.duplicates import service as duplicates_service
from backend.inventory.models import DuplicateMember, InventoryItem, KeptDuplicate
from backend.journal import Journal, JournalOperation, JournalRun
from backend.moves import MoveResult
from helpers import (
    ORIGIN,
    add_duplicate_mark,
    blocked_until,
    encode,
    image_bytes,
    scene,
    start_job,
)
from test_duplicates import Workspace, run_entry, state

PREVIEW = "/api/duplicates/preview"
MOVE = "/api/duplicates/move"
RUNS = "/api/history/runs"


class Env(Workspace):
    """A entrada, a Biblioteca e o banco do digiKam sintéticos."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.root = root
        self.old_folder = root / "Duplicatas antigas"

    def trash(self, run_id: int) -> Path:
        """A pasta que a execução `run_id` usa dentro da lixeira do app."""
        return self.root / "localappdata" / "mediatagger" / "trash" / str(run_id)

    def configure(  # type: ignore[override]
        self,
        *,
        digikam: bool = True,
        limit: int = DEFAULT_PHASH_LIMIT,
        library: Path | None = None,
    ) -> None:
        library = self.library if library is None else library
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.database) if digikam else ""),
                paths=PathsConfig(inbox=str(self.inbox), library=str(library)),
                duplicates=DuplicatesConfig(phash_limit=limit),
                # As fotos sintéticas são pequenas: nenhuma entra na limpeza por resolução baixa.
                cleanup=CleanupConfig(min_side=1),
            )
        )


@pytest.fixture
def env(app_dirs: Path) -> Env:
    workspace = Env(app_dirs)
    workspace.configure(digikam=False)
    return workspace


def photo(seed: int) -> bytes:
    return encode(scene(seed, (320, 240)), quality=90)


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def wait(client: TestClient) -> None:
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]


def preview(client: TestClient) -> dict:
    response = client.post(PREVIEW, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()


def move_request(client: TestClient, data: dict, ids: list[int] | None = None):
    chosen = [item["item_id"] for item in data["items"]] if ids is None else ids
    return client.post(
        MOVE, json={"fingerprint": data["fingerprint"], "item_ids": chosen}, headers=ORIGIN
    )


def move_all(client: TestClient, ids: list[int] | None = None) -> dict:
    response = move_request(client, preview(client), ids)
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def undo_preview(client: TestClient, run_id: int) -> dict:
    response = client.post(f"{RUNS}/{run_id}/undo/preview", headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()


def undo(client: TestClient, run_id: int) -> dict:
    data = undo_preview(client, run_id)
    response = client.post(
        f"{RUNS}/{run_id}/undo", json={"fingerprint": data["fingerprint"]}, headers=ORIGIN
    )
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def runs(client: TestClient) -> list[dict]:
    return client.get(RUNS).json()


def report(client: TestClient, run_id: int) -> dict:
    return client.get(f"{RUNS}/{run_id}/report").json()


def missing_by_name(client: TestClient) -> dict[str, bool]:
    with state(client).session() as session:
        return {Path(item.path).name: item.missing for item in session.query(InventoryItem)}


def marked_names(client: TestClient) -> set[str]:
    with state(client).session() as session:
        return {
            Path(member.path).name
            for member in session.query(DuplicateMember).filter_by(role="copy")
            if member.location == "inbox"
        }


def operations(client: TestClient, run_id: int) -> list[JournalOperation]:
    with state(client).session() as session:
        return list(
            session.query(JournalOperation).filter_by(run_id=run_id).order_by(JournalOperation.id)
        )


# --- o aceite: mover e desfazer -------------------------------------------------------------


def test_each_preview_item_carries_the_similarity_of_the_group_badge(make_client, env: Env) -> None:
    base = scene(4)
    env.put("a_original.jpg", encode(base, quality=95))
    env.put("b_copia.jpg", encode(base, quality=95))
    env.put("c_reduzida.jpg", encode(base.resize((500, 375)), quality=85))
    client = make_client()
    run_entry(client)

    items = {item["relative_path"]: item for item in preview(client)["items"]}

    assert items["b_copia.jpg"]["similarity"] == 100
    reduced = items["c_reduzida.jpg"]
    assert reduced["kind"] == "perceptual"
    assert reduced["similarity"] == duplicates_service.similarity_percent(
        "perceptual", reduced["distance"]
    )
    assert reduced["similarity"] < 100


@pytest.mark.parametrize("between_volumes", [False, True], ids=["same_volume", "between_volumes"])
def test_the_exact_duplicates_go_to_the_trash_and_undo_brings_each_back_with_the_same_hash(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch, between_volumes: bool
) -> None:
    if between_volumes:
        monkeypatch.setattr(moves, "same_volume", lambda source, destination: False)
    content = photo(1)
    env.put("a.jpg", content)
    env.put("evento/y.jpg", content)
    env.put("evento/z.jpg", content)
    env.put("outra.jpg", photo(2))
    client = make_client()
    run_entry(client)

    data = preview(client)
    assert [item["relative_path"] for item in data["items"]] == [
        os.path.join("evento", "y.jpg"),
        os.path.join("evento", "z.jpg"),
    ]
    first = data["items"][0]
    assert first["original_path"] == os.path.normpath(env.inbox / "a.jpg")
    assert (first["original_location"], first["kind"], first["distance"]) == ("inbox", "exact", 0)

    job = move_all(client)

    assert job["kind"] == "move_duplicates"
    trash = env.trash(job["subject_id"])
    for name in ("y.jpg", "z.jpg"):
        assert (trash / "evento" / name).read_bytes() == content
        assert not (env.inbox / "evento" / name).exists()
    assert (env.inbox / "a.jpg").exists() and (env.inbox / "outra.jpg").exists()
    assert missing_by_name(client) == {
        "a.jpg": False,
        "y.jpg": True,
        "z.jpg": True,
        "outra.jpg": False,
    }
    assert marked_names(client) == set()
    [run] = runs(client)
    assert (run["id"], run["kind"], run["status"]) == (job["subject_id"], "move_duplicates", "done")
    assert (run["done"], run["skipped"], run["failed"], run["can_undo"]) == (2, 0, 0, True)

    undo_job = undo(client, run["id"])

    assert undo_job["kind"] == "undo"
    for name in ("y.jpg", "z.jpg"):
        back = env.inbox / "evento" / name
        assert sha(back.read_bytes()) == sha(content)
        assert not (trash / "evento" / name).exists()
    assert missing_by_name(client)["y.jpg"] is False
    newest, original = runs(client)
    assert (newest["kind"], newest["status"], newest["undoes_run_id"], newest["done"]) == (
        "undo",
        "done",
        run["id"],
        2,
    )
    assert (original["undone"], original["can_undo"]) == (True, False)
    response = client.post(f"{RUNS}/{run['id']}/undo/preview", headers=ORIGIN)
    assert response.status_code == 400
    # A próxima rodada da Entrada marca de novo o que ainda é duplicata.
    run_entry(client)
    assert marked_names(client) == {"y.jpg", "z.jpg"}


def test_the_sidecar_goes_with_the_media_and_arrives_first_in_both_directions(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    (env.inbox / "z.jpg.xmp").write_bytes(b"tags")
    calls: list[str] = []
    real_move = journal.move_file

    def spy(source: str, destination: str) -> MoveResult:
        calls.append(Path(source).name)
        return real_move(source, destination)

    monkeypatch.setattr(journal, "move_file", spy)
    client = make_client()
    run_entry(client)

    job = move_all(client)

    assert calls == ["z.jpg.xmp", "z.jpg"]
    assert [op.role for op in operations(client, job["subject_id"])] == ["sidecar", "media"]
    assert (env.trash(job["subject_id"]) / "z.jpg.xmp").read_bytes() == b"tags"
    assert not (env.inbox / "z.jpg.xmp").exists()

    calls.clear()
    undo(client, job["subject_id"])

    assert calls == ["z.jpg.xmp", "z.jpg"]
    assert (env.inbox / "z.jpg.xmp").read_bytes() == b"tags"


# --- a prévia e a execução ------------------------------------------------------------------


def test_a_preview_that_changed_answers_409_with_the_new_preview_and_moves_nothing(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    seen = preview(client)
    (env.inbox / "z.jpg.xmp").write_bytes(b"chegou depois")

    response = move_request(client, seen)

    assert response.status_code == 409
    body = response.json()
    assert body["preview"]["fingerprint"] != seen["fingerprint"]
    assert body["preview"]["items"][0]["has_sidecar"] is True
    assert "mudou" in body["detail"]
    assert (env.inbox / "z.jpg").exists()
    assert runs(client) == []
    # Com a prévia nova, a execução segue.
    assert move_request(client, body["preview"]).status_code == 200
    wait(client)


def hold_executor(client: TestClient) -> threading.Event:
    """Põe um trabalho a rodar no executor até o teste liberar."""
    release = threading.Event()
    start_job(
        client.app.state.jobs,  # type: ignore[attr-defined]
        "inventory",
        None,
        done=0,
        total=1,
        work=blocked_until(release),
    )
    return release


def test_a_move_asked_while_another_job_runs_waits_and_moves_when_its_turn_comes(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    data = preview(client)
    release = hold_executor(client)

    response = move_request(client, data)

    assert response.status_code == 200
    assert (response.json()["status"], response.json()["kind"]) == ("queued", "move_duplicates")
    # Um pedido igual, ainda na fila, é a mesma tarefa.
    assert move_request(client, data).json()["queue_id"] == response.json()["queue_id"]
    assert len(client.get("/api/jobs").json()["queued"]) == 1
    assert (env.inbox / "z.jpg").exists()
    release.set()
    wait(client)
    assert not (env.inbox / "z.jpg").exists()
    assert len(runs(client)) == 1


def test_a_queued_move_whose_preview_changed_ends_with_the_reason_and_touches_nothing(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    data = preview(client)
    release = hold_executor(client)
    assert move_request(client, data).json()["status"] == "queued"
    (env.inbox / "z.jpg.xmp").write_bytes(b"chegou depois")

    release.set()
    wait(client)

    ended = client.get("/api/jobs").json()["recent"][0]
    assert (ended["kind"], ended["status"]) == ("move_duplicates", "failed")
    assert ended["error"] == "A prévia mudou: abra a tela e confirme de novo."
    assert ended["id"] is None
    assert (env.inbox / "z.jpg").exists()
    # A conferência vem antes do diário: nenhuma execução, nem vazia.
    assert runs(client) == []


def test_nothing_marked_or_a_foreign_id_is_refused(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    data = preview(client)

    assert move_request(client, data, []).status_code == 400
    assert move_request(client, data, [987654]).status_code == 400
    assert (env.inbox / "z.jpg").exists()


# --- a desmarcada segue como cópia do grupo -------------------------------------------------


def test_taking_only_the_identical_copy_keeps_the_group_with_the_similar_one(
    make_client, env: Env
) -> None:
    base = scene(8)
    env.put("a.jpg", encode(base, quality=95))
    env.put("b.jpg", encode(base, quality=95))
    env.put("c.jpg", encode(base.resize((800, 600)), quality=60))
    env.put("outra.jpg", photo(2))
    client = make_client()
    run_entry(client)
    data = preview(client)
    b_id = next(item["item_id"] for item in data["items"] if item["relative_path"] == "b.jpg")
    assert marked_names(client) == {"b.jpg", "c.jpg"}

    move_all(client, [b_id])

    assert marked_names(client) == {"c.jpg"}
    with state(client).session() as session:
        assert session.query(KeptDuplicate).count() == 0
        roles = {Path(m.path).name: m.role for m in session.query(DuplicateMember)}
    assert roles == {"a.jpg": "reference", "c.jpg": "copy"}

    # A busca de novo remonta o grupo igual: a desmarcada nunca virou decisão.
    def members() -> list[tuple[str, str, int]]:
        [group] = client.get("/api/duplicates/groups").json()["groups"]
        return [(Path(m["path"]).name, m["role"], m["similarity"]) for m in group["members"]]

    before = members()
    run_entry(client)
    assert members() == before == [("a.jpg", "reference", None), ("c.jpg", "copy", 97)]
    assert marked_names(client) == {"c.jpg"}


# --- desfazer com o disco em outro estado ---------------------------------------------------


def moved_pair(client_factory, env: Env) -> tuple[TestClient, int, bytes]:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = client_factory()
    run_entry(client)
    job = move_all(client)
    return client, job["subject_id"], content


def test_undo_with_the_origin_taken_by_the_same_content_removes_only_the_copy(
    make_client, env: Env
) -> None:
    client, run_id, content = moved_pair(make_client, env)
    (env.inbox / "z.jpg").write_bytes(content)

    steps = undo_preview(client, run_id)["steps"]
    assert [step["action"] for step in steps] == ["remove_copy"]
    undo(client, run_id)

    assert (env.inbox / "z.jpg").read_bytes() == content
    assert not (env.trash(run_id) / "z.jpg").exists()
    newest = runs(client)[0]
    assert (newest["kind"], newest["done"]) == ("undo", 1)


def test_undo_with_the_origin_taken_by_another_file_touches_nothing_and_reports(
    make_client, env: Env
) -> None:
    client, run_id, content = moved_pair(make_client, env)
    (env.inbox / "z.jpg").write_bytes(b"outro arquivo")

    assert [step["action"] for step in undo_preview(client, run_id)["steps"]] == ["conflict"]
    undo_job = undo(client, run_id)

    assert (env.inbox / "z.jpg").read_bytes() == b"outro arquivo"
    assert (env.trash(run_id) / "z.jpg").read_bytes() == content
    [issue] = report(client, undo_job["subject_id"])["issues"]
    assert issue["status"] == "skipped"
    assert "ocupada" in issue["reason"]
    assert missing_by_name(client)["z.jpg"] is True


def test_an_undo_preview_that_changed_answers_409(make_client, env: Env) -> None:
    client, run_id, _ = moved_pair(make_client, env)
    seen = undo_preview(client, run_id)
    (env.inbox / "z.jpg").write_bytes(b"chegou depois")

    response = client.post(
        f"{RUNS}/{run_id}/undo", json={"fingerprint": seen["fingerprint"]}, headers=ORIGIN
    )

    assert response.status_code == 409
    assert response.json()["preview"]["steps"][0]["action"] == "conflict"
    assert (env.trash(run_id) / "z.jpg").exists()


def seed_interrupted_run(client: TestClient, env: Env) -> int:
    """Uma execução interrompida, de antes da lixeira (o destino é uma pasta qualquer, que a
    configuração não conhece), com uma operação pendente em cada estado do disco."""
    db = state(client)
    log = Journal(db)
    run_id = log.begin_run("move_duplicates")
    env.old_folder.mkdir()
    cases = {
        # só o destino existe: a operação aconteceu
        "so_destino.jpg": (False, True, b"1", b"1"),
        # só a origem existe: a operação não aconteceu
        "so_origem.jpg": (True, False, b"2", b"2"),
        # os dois existem com o mesmo conteúdo: a mudança entre discos parou depois da cópia
        "mesmo_hash.jpg": (True, True, b"3", b"3"),
        # os dois existem com conteúdo diferente
        "hash_diferente.jpg": (True, True, b"4", b"5"),
    }
    with db.session() as session:
        for name, (at_source, at_destination, source_bytes, destination_bytes) in cases.items():
            if at_source:
                (env.inbox / name).write_bytes(source_bytes)
            if at_destination:
                (env.old_folder / name).write_bytes(destination_bytes)
            session.add(
                JournalOperation(
                    run_id=run_id,
                    role="media",
                    source=str(env.inbox / name),
                    destination=str(env.old_folder / name),
                    status="pending",
                )
            )
        session.commit()
    log.finish_run(run_id, "interrupted")
    return run_id


def test_undo_of_an_interrupted_run_reads_each_pending_operation_from_the_disk(
    make_client, env: Env
) -> None:
    client = make_client()
    run_id = seed_interrupted_run(client, env)
    assert runs(client)[0]["pending"] == 4

    steps = undo_preview(client, run_id)["steps"]
    assert {Path(step["source"]).name: step["action"] for step in steps} == {
        "so_destino.jpg": "restore",
        "so_origem.jpg": "already_back",
        "mesmo_hash.jpg": "remove_copy",
        "hash_diferente.jpg": "conflict",
    }
    undo_job = undo(client, run_id)

    assert (env.inbox / "so_destino.jpg").read_bytes() == b"1"
    assert not (env.old_folder / "so_destino.jpg").exists()
    assert (env.inbox / "so_origem.jpg").read_bytes() == b"2"
    assert (env.inbox / "mesmo_hash.jpg").read_bytes() == b"3"
    assert not (env.old_folder / "mesmo_hash.jpg").exists()
    assert (env.inbox / "hash_diferente.jpg").read_bytes() == b"4"
    assert (env.old_folder / "hash_diferente.jpg").read_bytes() == b"5"
    original = {Path(op.source).name: op.status for op in operations(client, run_id)}
    assert original["so_destino.jpg"] == "done"
    assert original["so_origem.jpg"] == "skipped"
    issues = report(client, undo_job["subject_id"])["issues"]
    assert {Path(issue["destination"]).name for issue in issues} == {
        "so_origem.jpg",
        "hash_diferente.jpg",
    }


def test_a_run_left_running_by_a_dead_app_becomes_interrupted(make_client, env: Env) -> None:
    client = make_client()
    log = Journal(state(client))
    run_id = log.begin_run("move_duplicates")

    journal.mark_interrupted(state(client))

    with state(client).session() as session:
        run = session.get(JournalRun, run_id)
        assert run is not None
        assert (run.status, run.finished_at is not None) == ("interrupted", True)


# --- sem pasta de destino na configuração ---------------------------------------------------


def test_the_preview_and_the_move_need_only_the_inbox(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    save_config(AppConfig(paths=PathsConfig(inbox=str(env.inbox), library=str(env.library))))
    client = make_client()
    run_entry(client)

    job = move_all(client)

    assert (env.trash(job["subject_id"]) / "z.jpg").read_bytes() == content


# --- a miniatura do original ----------------------------------------------------------------


def member_thumbnail_url(member_id: int) -> str:
    return f"/api/duplicates/members/{member_id}/thumbnail"


def member_id_of(client: TestClient, name: str) -> int:
    """O registro do grupo da mídia que termina em `name`."""
    with state(client).session() as session:
        return next(
            member.id for member in session.query(DuplicateMember) if member.path.endswith(name)
        )


def test_the_original_thumbnail_follows_the_exif_orientation_and_is_cached(
    make_client, env: Env, app_dirs: Path
) -> None:
    pixels = Image.new("RGB", (640, 480), (30, 90, 200))
    content = encode(pixels, exif=_orientation(6))
    env.add_to_library("original.jpg", content)
    env.put("copia.jpg", content)
    env.configure(digikam=True)
    client = make_client()
    run_entry(client)
    member_id = member_id_of(client, "original.jpg")
    original_before = (env.library / "original.jpg").stat().st_mtime_ns

    response = client.get(member_thumbnail_url(member_id))

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    image = Image.open(io.BytesIO(response.content))
    # 640x480 com orientação 6 vira 480x640 e cabe em 320 px: 240x320.
    assert image.size == (240, 320)
    cached = list(
        (app_dirs / "localappdata" / "mediatagger" / "thumbnails" / "originals").glob("*")
    )
    assert len(cached) == 1
    assert client.get(member_thumbnail_url(member_id)).status_code == 200
    assert (env.library / "original.jpg").stat().st_mtime_ns == original_before
    assert (env.library / "original.jpg").read_bytes() == content


def _orientation(value: int) -> Image.Exif:
    exif = Image.Exif()
    exif[0x0112] = value
    return exif


def test_the_member_thumbnail_serves_only_members_of_an_existing_group(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    env.put("outra.jpg", photo(2))
    client = make_client()
    run_entry(client)
    reference = member_id_of(client, "a.jpg")
    copy = member_id_of(client, "z.jpg")

    # Os dois lados do grupo têm miniatura; `outra.jpg` não é duplicata e não tem registro.
    assert client.get(member_thumbnail_url(reference)).status_code == 200
    assert client.get(member_thumbnail_url(copy)).status_code == 200
    assert client.get(member_thumbnail_url(987654)).status_code == 404

    move_all(client)

    assert client.get(member_thumbnail_url(copy)).status_code == 404


def test_a_video_member_has_no_thumbnail(make_client, env: Env) -> None:
    video = env.root / "filme.mp4"
    video.write_bytes(b"video")
    env.put("copia.jpg", image_bytes())
    client = make_client()
    run_entry(client)
    with state(client).session() as session:
        item_id = session.query(InventoryItem).one().id
        add_duplicate_mark(
            session,
            item_id=item_id,
            original_path=str(video),
            original_location="library",
            kind="exact",
            distance=0,
        )
        session.commit()

    assert client.get(member_thumbnail_url(member_id_of(client, "filme.mp4"))).status_code == 404


# --- Host e Origin --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", PREVIEW),
        ("post", MOVE),
        ("post", f"{RUNS}/1/undo/preview"),
        ("post", f"{RUNS}/1/undo"),
    ],
)
def test_the_new_mutating_routes_check_the_origin(make_client, method: str, path: str) -> None:
    client = make_client()

    response = client.request(method, path, json={}, headers={"Origin": "http://outro.test"})

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", PREVIEW),
        ("post", MOVE),
        ("get", RUNS),
        ("get", f"{RUNS}/1/report"),
        ("post", f"{RUNS}/1/undo/preview"),
        ("post", f"{RUNS}/1/undo"),
        ("get", member_thumbnail_url(1)),
    ],
)
def test_the_new_routes_check_the_host(make_client, method: str, path: str) -> None:
    client = make_client()

    response = client.request(method, path, json={}, headers={"Host": "outro.test", **ORIGIN})

    assert response.status_code == 403


def test_moving_stops_between_files_and_the_rest_stays_in_the_new_preview(
    make_client, env: Env
) -> None:
    content = photo(1)
    for name in ("a.jpg", "x.jpg", "y.jpg"):
        env.put(name, content)
    client = make_client()
    run_entry(client)
    send_to_trash = duplicates_service.send_to_trash
    calls: list[int] = []

    def spy(*args, **kwargs):
        result = send_to_trash(*args, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            client.app.state.jobs.request_stop()  # type: ignore[attr-defined]
        return result

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(duplicates_service, "send_to_trash", spy)
        stopped = move_all(client)

    assert stopped["total"] == 2
    assert runs(client)[0]["status"] == "stopped"
    remaining = preview(client)["items"]
    assert len(remaining) == 1
    move_all(client)

    assert preview(client)["items"] == []
    assert runs(client)[0]["status"] == "done"
