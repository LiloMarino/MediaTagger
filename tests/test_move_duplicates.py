import hashlib
import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from helpers import ORIGIN, encode, image_bytes, scene
from mediatagger import journal, moves
from mediatagger.config import (
    DEFAULT_PHASH_LIMIT,
    AppConfig,
    DigikamConfig,
    DuplicatesConfig,
    PathsConfig,
    save_config,
)
from mediatagger.inventory.duplicates import MediaRecord, compute_marks
from mediatagger.inventory.models import DuplicateMark, InventoryItem, KeptDuplicate
from mediatagger.jobs import Job
from mediatagger.journal import Journal, JournalOperation, JournalRun
from mediatagger.moves import MoveResult
from test_duplicates import Workspace, run_entry, state

PREVIEW = "/api/duplicates/preview"
MOVE = "/api/duplicates/move"
RUNS = "/api/history/runs"


class Env(Workspace):
    """A entrada, a Biblioteca, o banco do digiKam e a pasta de duplicatas sintéticos."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.root = root
        self.duplicates = root / "Duplicatas"

    def configure(  # type: ignore[override]
        self,
        *,
        digikam: bool = True,
        limit: int = DEFAULT_PHASH_LIMIT,
        duplicates: Path | str | None = None,
        library: Path | None = None,
    ) -> None:
        folder = self.duplicates if duplicates is None else duplicates
        library = self.library if library is None else library
        save_config(
            AppConfig(
                digikam=DigikamConfig(database=str(self.database) if digikam else ""),
                paths=PathsConfig(
                    inbox=str(self.inbox), library=str(library), duplicates=str(folder)
                ),
                duplicates=DuplicatesConfig(phash_limit=limit),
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
        names = dict(session.query(InventoryItem.id, InventoryItem.path))
        return {Path(names[mark.item_id]).name for mark in session.query(DuplicateMark)}


def operations(client: TestClient, run_id: int) -> list[JournalOperation]:
    with state(client).session() as session:
        return list(
            session.query(JournalOperation).filter_by(run_id=run_id).order_by(JournalOperation.id)
        )


# --- o aceite: mover e desfazer -------------------------------------------------------------


@pytest.mark.parametrize("between_volumes", [False, True], ids=["same_volume", "between_volumes"])
def test_the_exact_duplicates_go_to_the_folder_and_undo_brings_each_back_with_the_same_hash(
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
    assert not env.duplicates.exists()

    data = preview(client)
    assert [item["relative_path"] for item in data["items"]] == [
        os.path.join("evento", "y.jpg"),
        os.path.join("evento", "z.jpg"),
    ]
    first = data["items"][0]
    assert first["original_path"] == os.path.normpath(env.inbox / "a.jpg")
    assert (first["original_location"], first["kind"], first["distance"]) == ("inbox", "exact", 0)
    assert first["destination"] == str(env.duplicates / "evento" / "y.jpg")
    assert first["name_exists"] is False

    job = move_all(client)

    assert job["kind"] == "move_duplicates"
    for name in ("y.jpg", "z.jpg"):
        assert (env.duplicates / "evento" / name).read_bytes() == content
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
        assert not (env.duplicates / "evento" / name).exists()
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


def test_a_name_that_exists_at_the_destination_stays_in_the_inbox_and_in_the_report(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    env.put("y.jpg", content)
    (env.duplicates).mkdir()
    (env.duplicates / "z.jpg").write_bytes(b"outro arquivo")
    client = make_client()
    run_entry(client)

    data = preview(client)
    assert {item["relative_path"]: item["name_exists"] for item in data["items"]} == {
        "y.jpg": False,
        "z.jpg": True,
    }
    job = move_all(client)

    assert (env.duplicates / "z.jpg").read_bytes() == b"outro arquivo"
    assert (env.inbox / "z.jpg").read_bytes() == content
    assert (env.duplicates / "y.jpg").read_bytes() == content
    assert missing_by_name(client)["z.jpg"] is False
    [run] = runs(client)
    assert (run["done"], run["skipped"]) == (1, 1)
    [issue] = report(client, job["subject_id"])["issues"]
    assert issue["status"] == "skipped"
    assert issue["source"] == str(env.inbox / "z.jpg")
    assert "já existe" in issue["reason"]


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
    assert (env.duplicates / "z.jpg.xmp").read_bytes() == b"tags"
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
    env.duplicates.mkdir()
    (env.duplicates / "z.jpg").write_bytes(b"chegou depois")

    response = move_request(client, seen)

    assert response.status_code == 409
    body = response.json()
    assert body["preview"]["fingerprint"] != seen["fingerprint"]
    assert body["preview"]["items"][0]["name_exists"] is True
    assert "mudou" in body["detail"]
    assert (env.inbox / "z.jpg").exists()
    assert runs(client) == []
    # Com a prévia nova, a execução segue.
    assert move_request(client, body["preview"]).status_code == 200
    wait(client)


def test_the_fingerprint_covers_the_destination_folder(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    seen = preview(client)

    env.configure(digikam=False, duplicates=env.root / "Outra")

    assert move_request(client, seen).status_code == 409


def test_a_busy_executor_answers_409_with_the_reason(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    data = preview(client)
    with state(client).session() as session:
        session.add(
            Job(kind="inventory", status="running", done=0, total=5, started_at=journal.utc_now())
        )
        session.commit()

    response = move_request(client, data)

    assert response.status_code == 409
    assert "trabalho em andamento" in response.json()["detail"]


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


# --- a desmarcada vira mídia comum ----------------------------------------------------------


def test_the_unticked_duplicate_becomes_kept_and_returns_marked_only_if_its_content_changes(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("y.jpg", content)
    env.put("z.jpg", content)
    env.put("b.jpg", photo(2))
    client = make_client()
    run_entry(client)
    data = preview(client)
    z_id = next(item["item_id"] for item in data["items"] if item["relative_path"] == "z.jpg")
    y_id = next(item["item_id"] for item in data["items"] if item["relative_path"] == "y.jpg")

    move_all(client, [y_id])

    assert marked_names(client) == set()
    with state(client).session() as session:
        kept = session.query(KeptDuplicate).one()
        assert kept.item_id == z_id
    run_entry(client)
    assert marked_names(client) == set()
    assert client.get("/api/inventory/summary").json()["duplicates"]["new"] == 3

    # O conteúdo muda e passa a repetir outra mídia: a decisão antiga deixa de valer.
    (env.inbox / "z.jpg").write_bytes(photo(2))
    run_entry(client)
    assert marked_names(client) == {"z.jpg"}


def record(path: str, item_id: int, bits: int, side: int) -> MediaRecord:
    return MediaRecord(
        item_id, path, "photo", f"conteudo-{path}", f"{(1 << bits) - 1:016x}", side, side
    )


def test_a_kept_photo_is_not_marked_but_stays_the_original_of_another() -> None:
    # `k` fica a 3 bits de `p` e a 4 bits de `x`; `x` fica a 7 bits de `p`.
    p, k, x = record("p.jpg", 1, 0, 300), record("k.jpg", 2, 3, 200), record("x.jpg", 3, 7, 100)

    without_keep = {mark.item_id: mark.original_path for mark in compute_marks([p, k, x], [], 4)}
    with_keep = {
        mark.item_id: mark.original_path
        for mark in compute_marks([p, k, x], [], 4, kept=frozenset({2}))
    }

    assert without_keep == {2: "p.jpg", 3: "k.jpg"}
    assert with_keep == {3: "k.jpg"}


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
    assert not (env.duplicates / "z.jpg").exists()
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
    assert (env.duplicates / "z.jpg").read_bytes() == content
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
    assert (env.duplicates / "z.jpg").exists()


def seed_interrupted_run(client: TestClient, env: Env) -> int:
    """Uma execução interrompida com uma operação pendente em cada estado do disco."""
    db = state(client)
    log = Journal(db)
    run_id = log.begin_run("move_duplicates")
    env.duplicates.mkdir()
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
                (env.duplicates / name).write_bytes(destination_bytes)
            session.add(
                JournalOperation(
                    run_id=run_id,
                    role="media",
                    source=str(env.inbox / name),
                    destination=str(env.duplicates / name),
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
    assert not (env.duplicates / "so_destino.jpg").exists()
    assert (env.inbox / "so_origem.jpg").read_bytes() == b"2"
    assert (env.inbox / "mesmo_hash.jpg").read_bytes() == b"3"
    assert not (env.duplicates / "mesmo_hash.jpg").exists()
    assert (env.inbox / "hash_diferente.jpg").read_bytes() == b"4"
    assert (env.duplicates / "hash_diferente.jpg").read_bytes() == b"5"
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


# --- a pasta de duplicatas ------------------------------------------------------------------


def test_an_empty_duplicates_folder_is_refused_pointing_to_the_configuration(
    make_client, env: Env
) -> None:
    env.put("a.jpg", photo(1))
    env.configure(digikam=False, duplicates="")
    client = make_client()

    response = client.post(PREVIEW, headers=ORIGIN)

    assert response.status_code == 400
    assert "Configuração" in response.json()["detail"]


@pytest.mark.parametrize(
    "where",
    ["inbox", "inside_inbox", "library", "inside_library", "collection_root", "contains_inbox"],
)
def test_a_folder_inside_the_inbox_the_library_or_a_collection_root_is_refused(
    make_client, env: Env, where: str
) -> None:
    env.put("a.jpg", photo(1))
    folders = {
        "inbox": env.inbox,
        "inside_inbox": env.inbox / "Duplicatas",
        "library": env.library,
        "inside_library": env.library / "Duplicatas",
        "collection_root": env.library.parent / "Duplicatas",
        "contains_inbox": env.root,
    }
    # A Biblioteca configurada fica fora da raiz: só a raiz do digiKam acusa essa pasta.
    other_library = env.root / "Outra" if where == "collection_root" else None
    env.configure(digikam=True, duplicates=folders[where], library=other_library)
    client = make_client()

    response = client.post(PREVIEW, headers=ORIGIN)

    assert response.status_code == 400
    assert "fora de" in response.json()["detail"]


def test_the_execution_checks_the_folder_again(make_client, env: Env) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    client = make_client()
    run_entry(client)
    seen = preview(client)

    env.configure(digikam=False, duplicates=env.inbox / "Duplicatas")

    response = move_request(client, seen)
    assert response.status_code == 400
    assert (env.inbox / "z.jpg").exists()


def test_the_duplicates_folder_is_a_configuration_key(make_client) -> None:
    client = make_client()
    config = client.get("/api/config").json()["config"]
    assert config["paths"]["duplicates"] == ""
    config["paths"]["duplicates"] = "D:/Duplicatas"

    assert client.put("/api/config", json=config, headers=ORIGIN).status_code == 200

    assert client.get("/api/config").json()["config"]["paths"]["duplicates"] == "D:/Duplicatas"


# --- a miniatura do original ----------------------------------------------------------------


def original_thumbnail_url(item_id: int) -> str:
    return f"/api/duplicates/items/{item_id}/original-thumbnail"


def item_id_of(client: TestClient, name: str) -> int:
    with state(client).session() as session:
        return next(item.id for item in session.query(InventoryItem) if item.path.endswith(name))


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
    item_id = item_id_of(client, "copia.jpg")
    original_before = (env.library / "original.jpg").stat().st_mtime_ns

    response = client.get(original_thumbnail_url(item_id))

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    image = Image.open(io.BytesIO(response.content))
    # 640x480 com orientação 6 vira 480x640 e cabe em 320 px: 240x320.
    assert image.size == (240, 320)
    cached = list(
        (app_dirs / "localappdata" / "mediatagger" / "thumbnails" / "originals").glob("*")
    )
    assert len(cached) == 1
    assert client.get(original_thumbnail_url(item_id)).status_code == 200
    assert (env.library / "original.jpg").stat().st_mtime_ns == original_before
    assert (env.library / "original.jpg").read_bytes() == content


def _orientation(value: int) -> Image.Exif:
    exif = Image.Exif()
    exif[0x0112] = value
    return exif


def test_the_original_thumbnail_serves_only_the_original_of_an_existing_mark(
    make_client, env: Env
) -> None:
    content = photo(1)
    env.put("a.jpg", content)
    env.put("z.jpg", content)
    env.put("outra.jpg", photo(2))
    client = make_client()
    run_entry(client)

    assert client.get(original_thumbnail_url(item_id_of(client, "z.jpg"))).status_code == 200
    # `a.jpg` é original, e `outra.jpg` não é duplicata: nenhum dos dois tem marca.
    assert client.get(original_thumbnail_url(item_id_of(client, "a.jpg"))).status_code == 404
    assert client.get(original_thumbnail_url(item_id_of(client, "outra.jpg"))).status_code == 404
    assert client.get(original_thumbnail_url(987654)).status_code == 404

    move_all(client)

    assert client.get(original_thumbnail_url(item_id_of(client, "z.jpg"))).status_code == 404


def test_a_video_original_has_no_thumbnail(make_client, env: Env) -> None:
    video = env.root / "filme.mp4"
    video.write_bytes(b"video")
    env.put("copia.jpg", image_bytes())
    client = make_client()
    run_entry(client)
    item_id = item_id_of(client, "copia.jpg")
    with state(client).session() as session:
        session.add(
            DuplicateMark(
                item_id=item_id,
                original_path=str(video),
                original_location="library",
                kind="exact",
                distance=0,
            )
        )
        session.commit()

    assert client.get(original_thumbnail_url(item_id)).status_code == 404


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
        ("get", original_thumbnail_url(1)),
    ],
)
def test_the_new_routes_check_the_host(make_client, method: str, path: str) -> None:
    client = make_client()

    response = client.request(method, path, json={}, headers={"Host": "outro.test", **ORIGIN})

    assert response.status_code == 403
