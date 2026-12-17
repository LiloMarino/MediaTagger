import hashlib
import io
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend import moves
from backend.inventory import thumbnails
from backend.inventory.models import InventoryItem
from backend.journal import Journal, JournalOperation
from backend.state import state_database_path
from backend.trash.service import send_to_trash, trash_dir
from helpers import ORIGIN, encode, make_video, scene
from test_duplicates import run_entry, state
from test_move_duplicates import Env, move_all, operations, runs, undo, undo_preview, wait

TRASH = "/api/trash"
RUNS = "/api/history/runs"


@pytest.fixture
def env(app_dirs: Path) -> Env:
    workspace = Env(app_dirs)
    workspace.configure(digikam=False)
    return workspace


def photo(seed: int) -> bytes:
    return encode(scene(seed, (320, 240)), quality=90)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def three_in_the_trash(env: Env, make_client) -> tuple[TestClient, int, dict[str, str]]:
    """Três cópias de `a.jpg` na entrada, uma com sidecar; a Duplicatas as leva para a lixeira.
    Devolve o cliente, a execução e o hash de cada mídia como estava na entrada."""
    content = photo(1)
    env.put("a.jpg", content)
    for name in ("x.jpg", "y.jpg", "evento/z.jpg"):
        env.put(name, content)
    (env.inbox / "x.jpg.xmp").write_bytes(b"tags de x")
    hashes = {
        name: hashlib.sha256(content).hexdigest() for name in ("x.jpg", "y.jpg", "evento/z.jpg")
    }
    client = make_client()
    run_entry(client)
    job = move_all(client)
    return client, job["subject_id"], hashes


def contents(client: TestClient) -> dict:
    response = client.get(f"{TRASH}/items")
    assert response.status_code == 200, response.text
    return response.json()


def operation_ids(client: TestClient, only: str | None = None) -> list[int]:
    return [
        item["operation_id"]
        for group in contents(client)["groups"]
        for item in group["items"]
        if only is None or item["origin_path"].endswith(only)
    ]


def restore(client: TestClient, ids: list[int]) -> dict:
    preview = client.post(f"{TRASH}/restore/preview", json={"operation_ids": ids}, headers=ORIGIN)
    assert preview.status_code == 200, preview.text
    response = client.post(
        f"{TRASH}/restore",
        json={"operation_ids": ids, "fingerprint": preview.json()["fingerprint"]},
        headers=ORIGIN,
    )
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def empty(client: TestClient) -> dict:
    preview = client.post(f"{TRASH}/empty/preview", headers=ORIGIN).json()
    response = client.post(
        f"{TRASH}/empty", json={"fingerprint": preview["fingerprint"]}, headers=ORIGIN
    )
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def run_of(client: TestClient, run_id: int) -> dict:
    return next(run for run in runs(client) if run["id"] == run_id)


def files_in_trash() -> list[Path]:
    return (
        [path for path in trash_dir().rglob("*") if path.is_file()] if trash_dir().exists() else []
    )


# --- o aceite: lixeira, desfazer, restaurar e esvaziar ---------------------------------------


@pytest.mark.parametrize("between_volumes", [False, True], ids=["same_volume", "between_volumes"])
def test_three_media_sent_to_the_trash_come_back_with_the_history_undo(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch, between_volumes: bool
) -> None:
    if between_volumes:
        monkeypatch.setattr(moves, "same_volume", lambda source, destination: False)
    client, run_id, hashes = three_in_the_trash(env, make_client)

    data = contents(client)
    [group] = data["groups"]
    assert (group["run_id"], group["run_kind"]) == (run_id, "move_duplicates")
    assert {Path(item["origin_path"]).name for item in group["items"]} == {
        "x.jpg",
        "y.jpg",
        "z.jpg",
    }
    assert {
        item["has_sidecar"] for item in group["items"] if item["origin_path"].endswith("x.jpg")
    } == {True}
    assert data["media"] == 3
    assert not (env.inbox / "x.jpg").exists()
    assert (env.trash(run_id) / "x.jpg.xmp").read_bytes() == b"tags de x"

    undo(client, run_id)

    for name, digest in hashes.items():
        assert sha(env.inbox / name) == digest
    assert (env.inbox / "x.jpg.xmp").read_bytes() == b"tags de x"
    assert contents(client)["groups"] == []
    assert files_in_trash() == []


def test_restoring_a_whole_execution_from_the_trash_returns_each_media_with_the_same_hash(
    make_client, env: Env
) -> None:
    client, run_id, hashes = three_in_the_trash(env, make_client)

    job = restore(client, operation_ids(client))

    assert job["kind"] == "restore"
    for name, digest in hashes.items():
        assert sha(env.inbox / name) == digest
    assert (env.inbox / "x.jpg.xmp").read_bytes() == b"tags de x"
    assert contents(client)["groups"] == []
    newest = runs(client)[0]
    assert (newest["kind"], newest["status"], newest["can_undo"]) == ("restore", "done", False)
    # Tudo o que a execução levou para a lixeira já voltou: não resta o que desfazer.
    original = run_of(client, run_id)
    assert (original["undone"], original["can_undo"]) == (False, False)
    with state(client).session() as session:
        missing = {Path(item.path).name: item.missing for item in session.query(InventoryItem)}
    assert missing["x.jpg"] is False


def test_restoring_one_media_leaves_the_rest_in_the_trash_and_the_history_undo_takes_the_rest(
    make_client, env: Env
) -> None:
    client, run_id, hashes = three_in_the_trash(env, make_client)

    restore(client, operation_ids(client, "y.jpg"))

    assert sha(env.inbox / "y.jpg") == hashes["y.jpg"]
    assert not (env.inbox / "x.jpg").exists()
    assert sorted(
        Path(i["origin_path"]).name for g in contents(client)["groups"] for i in g["items"]
    ) == [
        "x.jpg",
        "z.jpg",
    ]
    assert run_of(client, run_id)["can_undo"] is True
    steps = undo_preview(client, run_id)["steps"]
    assert {Path(step["source"]).name for step in steps} == {"x.jpg", "x.jpg.xmp", "z.jpg"}

    undo(client, run_id)

    assert sha(env.inbox / "x.jpg") == hashes["x.jpg"]
    assert sha(env.inbox / "evento" / "z.jpg") == hashes["evento/z.jpg"]
    assert files_in_trash() == []


def test_the_sidecar_is_restored_before_the_media(make_client, env: Env) -> None:
    client, _, _ = three_in_the_trash(env, make_client)

    restore(client, operation_ids(client, "x.jpg"))

    restore_run = runs(client)[0]
    done = [op for op in operations(client, restore_run["id"]) if op.status == "done"]
    assert [(op.role, Path(op.source).name) for op in done] == [
        ("sidecar", "x.jpg.xmp"),
        ("media", "x.jpg"),
    ]
    assert all(op.reverts_id is not None for op in done)


def test_restoring_to_an_occupied_origin_overwrites_nothing(make_client, env: Env) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    ids = operation_ids(client, "y.jpg")
    (env.inbox / "y.jpg").write_bytes(b"outro arquivo")

    preview = client.post(f"{TRASH}/restore/preview", json={"operation_ids": ids}, headers=ORIGIN)
    assert [step["action"] for step in preview.json()["steps"]] == ["conflict"]
    job = restore(client, ids)

    assert (env.inbox / "y.jpg").read_bytes() == b"outro arquivo"
    assert len(operation_ids(client, "y.jpg")) == 1
    [issue] = client.get(f"{RUNS}/{job['subject_id']}/report").json()["issues"]
    assert "ocupada" in issue["reason"]


def test_a_restore_preview_that_changed_answers_409_and_moves_nothing(
    make_client, env: Env
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    ids = operation_ids(client, "y.jpg")
    seen = client.post(f"{TRASH}/restore/preview", json={"operation_ids": ids}, headers=ORIGIN)
    (env.inbox / "y.jpg").write_bytes(b"chegou depois")

    response = client.post(
        f"{TRASH}/restore",
        json={"operation_ids": ids, "fingerprint": seen.json()["fingerprint"]},
        headers=ORIGIN,
    )

    assert response.status_code == 409
    assert response.json()["preview"]["steps"][0]["action"] == "conflict"
    assert len(operation_ids(client, "y.jpg")) == 1


def test_restoring_nothing_or_media_that_are_not_in_the_trash_is_refused(
    make_client, env: Env
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)

    for ids in ([], [987654]):
        response = client.post(
            f"{TRASH}/restore/preview", json={"operation_ids": ids}, headers=ORIGIN
        )
        assert response.status_code == 400


def test_emptying_the_trash_deletes_the_files_and_the_history_stops_offering_the_undo(
    make_client, env: Env
) -> None:
    client, run_id, _ = three_in_the_trash(env, make_client)
    run_dir = env.trash(run_id)
    expected_size = sum(path.stat().st_size for path in files_in_trash())

    preview = client.post(f"{TRASH}/empty/preview", headers=ORIGIN).json()
    assert (preview["files"], preview["sidecars"], preview["size_bytes"]) == (4, 1, expected_size)
    job = empty(client)

    assert job["kind"] == "empty_trash"
    assert files_in_trash() == []
    assert not run_dir.exists()
    assert contents(client)["groups"] == []
    assert not (env.inbox / "x.jpg").exists()
    newest = runs(client)[0]
    assert (newest["kind"], newest["status"], newest["done"]) == ("empty_trash", "done", 4)
    original = run_of(client, run_id)
    assert (original["can_undo"], original["undone"]) == (False, False)
    assert original["trash_emptied_at"] is not None
    response = client.post(f"{RUNS}/{run_id}/undo/preview", headers=ORIGIN)
    assert response.status_code == 400
    assert "esvaziar a lixeira" in response.json()["detail"]
    # Cada arquivo apagado entrou no diário, ligado à operação que o levou para a lixeira.
    purged = [op for op in operations(client, newest["id"])]
    assert {op.role for op in purged} == {"purge"}
    assert all(op.status == "done" and op.reverts_id is not None for op in purged)


def test_emptying_after_restoring_only_part_also_ends_the_undo_of_the_execution(
    make_client, env: Env
) -> None:
    client, run_id, hashes = three_in_the_trash(env, make_client)
    restore(client, operation_ids(client, "y.jpg"))
    assert run_of(client, run_id)["can_undo"] is True

    empty(client)

    assert sha(env.inbox / "y.jpg") == hashes["y.jpg"]
    original = run_of(client, run_id)
    assert (original["can_undo"], original["trash_emptied_at"] is not None) == (False, True)


def test_the_empty_and_restore_executions_are_not_undoable(make_client, env: Env) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    restore_job = restore(client, operation_ids(client, "y.jpg"))
    empty_job = empty(client)

    for job in (restore_job, empty_job):
        assert run_of(client, job["subject_id"])["can_undo"] is False
        response = client.post(f"{RUNS}/{job['subject_id']}/undo/preview", headers=ORIGIN)
        assert response.status_code == 400


def test_an_empty_preview_that_changed_answers_409_and_deletes_nothing(
    make_client, env: Env
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    seen = client.post(f"{TRASH}/empty/preview", headers=ORIGIN).json()
    restore(client, operation_ids(client, "y.jpg"))

    response = client.post(
        f"{TRASH}/empty", json={"fingerprint": seen["fingerprint"]}, headers=ORIGIN
    )

    assert response.status_code == 409
    assert response.json()["preview"]["files"] == 3
    assert len(files_in_trash()) == 3


def test_emptying_an_empty_trash_is_refused(make_client, env: Env) -> None:
    client = make_client()
    preview = client.post(f"{TRASH}/empty/preview", headers=ORIGIN).json()

    assert preview["files"] == 0
    response = client.post(
        f"{TRASH}/empty", json={"fingerprint": preview["fingerprint"]}, headers=ORIGIN
    )
    assert response.status_code == 400


# --- o que a lixeira não toca ----------------------------------------------------------------


def test_the_trash_sits_next_to_the_state_database_so_clearing_it_leaves_the_trash(
    make_client, env: Env
) -> None:
    client, run_id, _ = three_in_the_trash(env, make_client)
    database = state_database_path()
    assert trash_dir().parent == database.parent
    assert trash_dir() != database

    client.app.state.database.close()  # type: ignore[attr-defined]
    for suffix in ("", "-wal", "-shm"):
        Path(f"{database}{suffix}").unlink(missing_ok=True)

    assert (env.trash(run_id) / "x.jpg").exists()
    assert len(files_in_trash()) == 4


def test_the_thumbnail_comes_from_the_journal_path_and_only_for_media_in_the_trash(
    make_client, env: Env
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    [operation_id, *_] = operation_ids(client)

    ok = client.get(f"{TRASH}/items/{operation_id}/thumbnail")

    assert ok.status_code == 200
    assert ok.headers["content-type"] == "image/webp"
    assert client.get(f"{TRASH}/items/987654/thumbnail").status_code == 404
    with state(client).session() as session:
        sidecar_id = session.query(JournalOperation.id).filter_by(role="sidecar").scalar()
    assert client.get(f"{TRASH}/items/{sidecar_id}/thumbnail").status_code == 404


def video_in_the_trash(env: Env, make_client) -> tuple[TestClient, int, bytes]:
    """Um vídeo de 2 s, lido pelo inventário da entrada e levado para a lixeira por uma execução
    da Limpeza. Devolve o cliente, o id da operação e o conteúdo do vídeo."""
    make_video(env.inbox / "filme.mp4", seconds=2, size="640x360")
    original = (env.inbox / "filme.mp4").read_bytes()
    client = make_client()
    run_entry(client)
    journal = Journal(state(client))
    run_id = journal.begin_run("cleanup")
    send_to_trash(journal, run_id, str(env.inbox / "filme.mp4"), "filme.mp4")
    journal.finish_run(run_id, "done")
    [operation_id] = operation_ids(client)
    return client, operation_id, original


def trash_item(client: TestClient, operation_id: int) -> dict:
    return next(
        item
        for group in contents(client)["groups"]
        for item in group["items"]
        if item["operation_id"] == operation_id
    )


def test_the_thumbnail_of_a_video_is_its_middle_frame_from_the_inventory_duration(
    make_client, env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, operation_id, original = video_in_the_trash(env, make_client)
    durations: list[float | None] = []
    middle_frame = thumbnails.middle_frame

    def spy(path: Path, duration_seconds: float | None) -> bytes:
        durations.append(duration_seconds)
        return middle_frame(path, duration_seconds)

    monkeypatch.setattr(thumbnails, "middle_frame", spy)

    response = client.get(f"{TRASH}/items/{operation_id}/thumbnail")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.size == (320, 180)
    assert durations == [pytest.approx(2, abs=0.2)]
    assert client.get(f"{TRASH}/items/{operation_id}/thumbnail").content == response.content
    assert len(durations) == 1
    assert next(trash_dir().rglob("filme.mp4")).read_bytes() == original


def test_a_video_without_an_inventory_row_gets_its_duration_from_the_trash_file(
    make_client, env: Env
) -> None:
    client, operation_id, _ = video_in_the_trash(env, make_client)
    with state(client).session() as session:
        session.query(InventoryItem).delete()
        session.commit()

    assert trash_item(client, operation_id)["duration_seconds"] == pytest.approx(2, abs=0.2)
    assert client.get(f"{TRASH}/items/{operation_id}/thumbnail").status_code == 200


def test_the_listing_carries_the_duration_of_videos_and_none_for_photos(
    make_client, env: Env
) -> None:
    client, operation_id, _ = video_in_the_trash(env, make_client)
    env.put("foto.jpg", photo(2))
    run_entry(client)
    journal = Journal(state(client))
    run_id = journal.begin_run("cleanup")
    send_to_trash(journal, run_id, str(env.inbox / "foto.jpg"), "foto.jpg")
    journal.finish_run(run_id, "done")
    [photo_id] = operation_ids(client, "foto.jpg")

    assert trash_item(client, operation_id)["duration_seconds"] == pytest.approx(2, abs=0.2)
    assert trash_item(client, photo_id)["duration_seconds"] is None


def test_the_zoom_is_a_1600_px_image_for_a_photo_and_the_middle_frame_for_a_video(
    make_client, env: Env
) -> None:
    client, video_id, original = video_in_the_trash(env, make_client)
    env.put("grande.jpg", encode(scene(3, (2400, 1800)), quality=90))
    run_entry(client)
    journal = Journal(state(client))
    run_id = journal.begin_run("cleanup")
    send_to_trash(journal, run_id, str(env.inbox / "grande.jpg"), "grande.jpg")
    journal.finish_run(run_id, "done")
    [photo_id] = operation_ids(client, "grande.jpg")

    video = client.get(f"{TRASH}/items/{video_id}/zoom")
    big = client.get(f"{TRASH}/items/{photo_id}/zoom")

    assert video.status_code == big.status_code == 200
    assert video.headers["content-type"] == big.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(video.content)) as image:
        assert image.size == (640, 360)
    with Image.open(io.BytesIO(big.content)) as image:
        assert max(image.size) == 1600
    assert next(trash_dir().rglob("filme.mp4")).read_bytes() == original


def test_the_video_route_serves_the_trash_file_in_ranges_and_only_for_videos(
    make_client, env: Env
) -> None:
    client, video_id, original = video_in_the_trash(env, make_client)
    env.put("foto.jpg", photo(2))
    run_entry(client)
    journal = Journal(state(client))
    run_id = journal.begin_run("cleanup")
    send_to_trash(journal, run_id, str(env.inbox / "foto.jpg"), "foto.jpg")
    journal.finish_run(run_id, "done")
    [photo_id] = operation_ids(client, "foto.jpg")

    whole = client.get(f"{TRASH}/items/{video_id}/video")
    part = client.get(f"{TRASH}/items/{video_id}/video", headers={"Range": "bytes=0-99"})

    assert whole.status_code == 200
    assert whole.headers["content-type"] == "video/mp4"
    assert whole.content == original
    assert part.status_code == 206
    assert part.content == original[:100]
    assert client.get(f"{TRASH}/items/{photo_id}/video").status_code == 404


@pytest.mark.parametrize("route", ["thumbnail", "zoom", "video"])
def test_the_media_routes_answer_404_for_what_is_not_in_the_trash(
    make_client, env: Env, route: str
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)
    with state(client).session() as session:
        sidecar_id = session.query(JournalOperation.id).filter_by(role="sidecar").scalar()

    for operation_id in (987654, sidecar_id):
        response = client.get(f"{TRASH}/items/{operation_id}/{route}")
        assert response.status_code == 404
        assert response.json()["detail"] == "A mídia não está na lixeira."


# --- Host e Origin ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", f"{TRASH}/restore/preview"),
        ("post", f"{TRASH}/restore"),
        ("post", f"{TRASH}/empty/preview"),
        ("post", f"{TRASH}/empty"),
    ],
)
def test_the_mutating_trash_routes_check_the_origin(make_client, method: str, path: str) -> None:
    client = make_client()

    response = client.request(method, path, json={}, headers={"Origin": "http://outro.test"})

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", f"{TRASH}/items"),
        ("get", f"{TRASH}/items/1/thumbnail"),
        ("get", f"{TRASH}/items/1/zoom"),
        ("get", f"{TRASH}/items/1/video"),
        ("post", f"{TRASH}/restore/preview"),
        ("post", f"{TRASH}/empty/preview"),
    ],
)
def test_the_trash_routes_check_the_host(make_client, method: str, path: str) -> None:
    client = make_client()

    response = client.request(method, path, json={}, headers={"Host": "outro.test", **ORIGIN})

    assert response.status_code == 403


# --- parar entre um arquivo e outro e retomar --------------------------------------------------


@contextmanager
def stopping_after_first(client: TestClient, owner: object, name: str) -> Iterator[None]:
    """Dentro do bloco, a primeira chamada de `owner.name` pede a parada logo depois de voltar."""
    original = getattr(owner, name)
    calls: list[int] = []

    def spy(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            client.app.state.jobs.request_stop()  # type: ignore[attr-defined]
        return result

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(owner, name, spy)
        yield


def test_emptying_the_trash_stops_between_files_and_emptying_again_finishes(
    make_client, env: Env
) -> None:
    client, _, _ = three_in_the_trash(env, make_client)

    with stopping_after_first(client, Journal, "purge"):
        stopped = empty(client)

    assert (stopped["kind"], stopped["total"]) == ("empty_trash", 4)
    assert run_of(client, stopped["subject_id"])["status"] == "stopped"
    assert len(files_in_trash()) == 3

    empty(client)

    assert files_in_trash() == []


def test_restoring_stops_between_files_and_restoring_again_brings_back_the_rest(
    make_client, env: Env
) -> None:
    client, _, hashes = three_in_the_trash(env, make_client)
    ids = operation_ids(client)

    with stopping_after_first(client, Journal, "move"):
        stopped = restore(client, ids)

    assert run_of(client, stopped["subject_id"])["status"] == "stopped"
    assert 0 < len(operation_ids(client)) < len(ids)

    restore(client, operation_ids(client))

    assert operation_ids(client) == []
    for name in ("x.jpg", "y.jpg"):
        assert sha(env.inbox / name) == hashes[name]
    assert sha(env.inbox / "evento" / "z.jpg") == hashes["evento/z.jpg"]


def test_undoing_stops_between_files_and_undoing_again_finishes(make_client, env: Env) -> None:
    client, run_id, hashes = three_in_the_trash(env, make_client)

    with stopping_after_first(client, Journal, "move"):
        stopped = undo(client, run_id)

    assert run_of(client, stopped["subject_id"])["status"] == "stopped"
    assert files_in_trash() != []

    undo(client, run_id)

    assert files_in_trash() == []
    assert sha(env.inbox / "x.jpg") == hashes["x.jpg"]
