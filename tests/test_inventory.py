import ctypes
import hashlib
import io
import os
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.config import AppConfig, PathsConfig, save_config
from backend.inventory import service
from backend.inventory.dates import has_reliable_time
from backend.inventory.models import InventoryItem
from backend.inventory.video import extract_frame
from backend.jobs import Job
from backend.mediafiles import iter_source_files
from backend.state import StateDatabase
from helpers import ORIGIN, image_bytes, make_junction, make_video

RUN = "/api/inventory/run"
SUMMARY = "/api/inventory/summary"


@pytest.fixture
def inbox(app_dirs: Path) -> Path:
    folder = app_dirs / "Entrada"
    folder.mkdir()
    save_config(AppConfig(paths=PathsConfig(inbox=str(folder))))
    return folder


def put(inbox: Path, name: str, content: bytes | None = None) -> Path:
    path = inbox / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image_bytes() if content is None else content)
    return path


def run_inventory(client: TestClient) -> dict:
    response = client.post(RUN, headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]
    return response.json()


def rows(client: TestClient) -> dict[str, InventoryItem]:
    """As linhas do inventário pelo nome do arquivo."""
    database: StateDatabase = client.app.state.database  # type: ignore[attr-defined]
    with database.session() as session:
        return {Path(item.path).name: item for item in session.query(InventoryItem)}


def thumbnail(client: TestClient, item_id: int) -> Image.Image:
    response = client.get(f"/api/inventory/items/{item_id}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    image = Image.open(io.BytesIO(response.content))
    image.load()
    return image


# --- a data de cada mídia -------------------------------------------------------------------


def test_the_date_comes_from_the_exif_then_the_name_then_the_mtime(
    make_client, inbox: Path
) -> None:
    put(inbox, "IMG_20200101_000000.jpg", image_bytes(taken="2024:01:31 15:30:00"))
    put(inbox, "IMG_20240131_153000.jpg")
    mtime = put(inbox, "sem_data.jpg")
    os.utime(mtime, (1_700_000_000, 1_700_000_000))
    put(inbox, "VID_20240131_153000.mp4", b"video")
    video = put(inbox, "filme.mov", b"video")
    os.utime(video, (1_700_000_000, 1_700_000_000))

    client = make_client()
    run_inventory(client)
    items = rows(client)

    assert (
        items["IMG_20200101_000000.jpg"].date_source,
        items["IMG_20200101_000000.jpg"].taken_at,
    ) == (
        "exif",
        datetime(2024, 1, 31, 15, 30),
    )
    assert items["IMG_20240131_153000.jpg"].date_source == "filename"
    assert items["IMG_20240131_153000.jpg"].taken_at == datetime(2024, 1, 31, 15, 30)
    assert items["sem_data.jpg"].date_source == "mtime"
    assert items["sem_data.jpg"].taken_at == datetime.fromtimestamp(1_700_000_000)
    assert (
        items["VID_20240131_153000.mp4"].date_source,
        items["VID_20240131_153000.mp4"].kind,
    ) == (
        "filename",
        "video",
    )
    assert items["filme.mov"].date_source == "mtime"


# --- o que o inventário registra ------------------------------------------------------------


def test_each_file_is_registered_with_size_mtime_hash_and_kind(make_client, inbox: Path) -> None:
    content = image_bytes((80, 60))
    photo = put(inbox, "evento/foto.jpg", content)
    client = make_client()

    info = run_inventory(client)

    item = rows(client)["foto.jpg"]
    assert (item.path, item.size, item.mtime_ns) == (
        os.path.normpath(photo),
        len(content),
        photo.stat().st_mtime_ns,
    )
    assert item.sha256 == hashlib.sha256(content).hexdigest()
    assert (item.kind, item.missing, item.failure_reason) == ("photo", False, None)
    assert (info["kind"], info["subject_id"]) == ("inventory", None)


def test_the_original_media_is_only_read(make_client, inbox: Path) -> None:
    photo = put(inbox, "foto.jpg", image_bytes(orientation=6, taken="2024:01:31 15:30:00"))
    before = (photo.read_bytes(), photo.stat().st_mtime_ns)

    run_inventory(make_client())

    assert (photo.read_bytes(), photo.stat().st_mtime_ns) == before
    assert sorted(path.name for path in inbox.iterdir()) == ["foto.jpg"]


def test_other_types_are_registered_without_hash_date_or_thumbnail(
    make_client, inbox: Path
) -> None:
    notes = put(inbox, "notas.txt", b"texto")
    client = make_client()

    run_inventory(client)

    item = rows(client)["notas.txt"]
    assert (item.kind, item.size, item.mtime_ns) == ("other", 5, notes.stat().st_mtime_ns)
    assert (item.sha256, item.taken_at, item.date_source, item.has_thumbnail) == (
        None,
        None,
        None,
        False,
    )
    assert client.get(SUMMARY).json()["others"] == 1


def test_syncthing_folders_and_hidden_names_are_skipped(make_client, inbox: Path) -> None:
    put(inbox, "visivel.jpg")
    put(inbox, "viagem/dia1.jpg")
    put(inbox, ".stfolder/marcador.jpg")
    put(inbox, ".stversions/antiga.jpg")
    put(inbox, ".oculta/foto.jpg")
    put(inbox, ".foto_oculta.jpg")
    put(inbox, "~syncthing~chegando.jpg.tmp", b"x")
    client = make_client()

    run_inventory(client)

    assert sorted(rows(client)) == ["dia1.jpg", "visivel.jpg"]


@pytest.mark.skipif(os.name != "nt", reason="a junção é do Windows")
def test_each_file_shows_up_once_with_a_junction_in_the_folder(tmp_path: Path) -> None:
    inbox = tmp_path / "Entrada"
    inbox.mkdir()
    (inbox / "foto.jpg").write_bytes(image_bytes())
    make_junction(inbox / "Volta", inbox)

    assert [Path(file.path).name for file in iter_source_files(str(inbox))] == ["foto.jpg"]


@pytest.mark.skipif(os.name != "nt", reason="o atributo de oculto é do Windows")
def test_a_file_with_the_windows_hidden_attribute_is_skipped(inbox: Path) -> None:
    put(inbox, "visivel.jpg")
    hidden = put(inbox, "escondida.jpg")
    assert ctypes.windll.kernel32.SetFileAttributesW(str(hidden), 0x2)  # type: ignore[attr-defined]

    assert [Path(file.path).name for file in iter_source_files(str(inbox))] == ["visivel.jpg"]


# --- miniatura ------------------------------------------------------------------------------


def test_the_thumbnail_is_a_webp_up_to_320_px_in_the_exif_orientation(
    make_client, inbox: Path
) -> None:
    put(inbox, "retrato.jpg", image_bytes((800, 600), orientation=6))
    put(inbox, "pequena.jpg", image_bytes((100, 50)))
    client = make_client()

    run_inventory(client)

    items = rows(client)
    big = thumbnail(client, items["retrato.jpg"].id)
    # A orientação 6 vira a foto de lado: 800x600 passa a 600x800 e então cabe em 320.
    assert (big.format, big.size) == ("WEBP", (240, 320))
    small = thumbnail(client, items["pequena.jpg"].id)
    assert small.size == (100, 50)
    assert items["retrato.jpg"].has_thumbnail


def test_a_heic_gets_its_thumbnail_too(make_client, inbox: Path) -> None:
    try:
        heic = image_bytes((1600, 800), fmt="HEIF", taken="2024:01:31 15:30:00")
    except (KeyError, ValueError, OSError) as error:
        pytest.skip(f"o pillow-heif não gravou um HEIC neste ambiente: {error}")
    put(inbox, "foto.heic", heic)
    client = make_client()

    run_inventory(client)

    item = rows(client)["foto.heic"]
    assert thumbnail(client, item.id).size == (320, 160)
    assert item.date_source == "exif"


def test_a_video_ffmpeg_cannot_read_is_registered_with_the_reason_and_no_thumbnail(
    make_client, inbox: Path
) -> None:
    put(inbox, "filme.mp4", b"video")
    client = make_client()

    run_inventory(client)

    item = rows(client)["filme.mp4"]
    assert (item.kind, item.has_thumbnail, item.sha256 is not None) == ("video", False, True)
    assert (item.content_hash, item.duration_seconds) == (None, None)
    assert "FFmpeg" in (item.failure_reason or "")


def test_a_video_has_the_middle_frame_as_thumbnail_and_the_duration(
    make_client, inbox: Path, tmp_path: Path
) -> None:
    make_video(inbox / "filme.mp4", seconds=2, size="320x180")
    client = make_client()

    run_inventory(client)

    item = rows(client)["filme.mp4"]
    assert (item.kind, item.failure_reason, item.has_thumbnail) == ("video", None, True)
    assert item.duration_seconds == pytest.approx(2, abs=0.1)
    image = thumbnail(client, item.id)
    assert image.size == (320, 180)
    assert item.sharpness is not None
    # O quadro do meio é o de 1 s: o `testsrc` desenha o tempo no quadro, e o do meio difere do
    # primeiro.
    first = tmp_path / "primeiro.jpg"
    first.write_bytes(extract_frame(inbox / "filme.mp4", 0))
    assert image.tobytes() != Image.open(first).convert("RGB").resize(image.size).tobytes()


def test_the_video_date_is_the_container_creation_time_in_local_time(
    make_client, inbox: Path
) -> None:
    make_video(inbox / "VID_20200101_000000.mp4", creation_time="2024-01-31T15:30:00Z")
    make_video(inbox / "VID_20240215_101500.mp4", seconds=1.5)
    zeroed = make_video(inbox / "zerado.mp4", seconds=2, creation_time="1970-01-01T00:00:00Z")
    os.utime(zeroed, (1_700_000_000, 1_700_000_000))
    client = make_client()

    run_inventory(client)
    items = rows(client)

    expected = datetime(2024, 1, 31, 15, 30, tzinfo=UTC).astimezone().replace(tzinfo=None)
    with_date = items["VID_20200101_000000.mp4"]
    assert (with_date.date_source, with_date.taken_at) == ("container", expected)
    assert has_reliable_time(with_date.path, with_date.date_source)
    # Sem `creation_time`, o nome vale; com o valor zerado e sem data no nome, o mtime.
    named = items["VID_20240215_101500.mp4"]
    assert (named.date_source, named.taken_at) == ("filename", datetime(2024, 2, 15, 10, 15))
    unnamed = items["zerado.mp4"]
    assert (unnamed.date_source, unnamed.taken_at) == (
        "mtime",
        datetime.fromtimestamp(1_700_000_000),
    )


def test_a_photo_and_a_video_of_the_same_moment_share_the_same_taken_at(
    make_client, inbox: Path
) -> None:
    moment = datetime(2024, 1, 31, 15, 30, tzinfo=UTC).astimezone().replace(tzinfo=None)
    put(inbox, "foto.jpg", image_bytes(taken=moment.strftime("%Y:%m:%d %H:%M:%S")))
    make_video(inbox / "filme.mp4", creation_time="2024-01-31T15:30:00Z")
    client = make_client()

    run_inventory(client)
    items = rows(client)

    assert items["foto.jpg"].taken_at == items["filme.mp4"].taken_at == moment


def test_the_thumbnail_route_answers_404_for_an_unknown_id(make_client, inbox: Path) -> None:
    assert make_client().get("/api/inventory/items/999/thumbnail").status_code == 404


def test_the_thumbnail_route_checks_the_host(make_client, inbox: Path) -> None:
    put(inbox, "foto.jpg")
    client = make_client()
    run_inventory(client)
    item_id = rows(client)["foto.jpg"].id

    response = client.get(
        f"/api/inventory/items/{item_id}/thumbnail", headers={"Host": "outro.test"}
    )

    assert response.status_code == 403


# --- foto que não abre ----------------------------------------------------------------------


def test_a_corrupted_photo_is_registered_with_the_reason_and_the_inventory_goes_on(
    make_client, inbox: Path
) -> None:
    put(inbox, "Evento/Natal/a_quebrada.jpg", b"isto nao e uma imagem")
    put(inbox, "b_boa.jpg")
    client = make_client()

    run_inventory(client)

    items = rows(client)
    broken = items["a_quebrada.jpg"]
    assert "abrir" in (broken.failure_reason or "")
    assert (broken.has_thumbnail, broken.sha256 is not None) == (False, True)
    assert broken.date_source == "mtime"
    assert items["b_boa.jpg"].failure_reason is None
    assert items["b_boa.jpg"].has_thumbnail
    failures = client.get("/api/inventory/failures").json()
    assert [item["relative_path"] for item in failures] == [
        os.path.join("Evento", "Natal", "a_quebrada.jpg")
    ]
    assert failures[0]["path"] == os.path.normpath(inbox / "Evento" / "Natal" / "a_quebrada.jpg")
    assert client.get(SUMMARY).json()["failed"] == 1


# --- retomada -------------------------------------------------------------------------------


class Calls:
    """Conta os arquivos que o inventário processou de fato."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.names: list[str] = []
        original = service.process_file

        def counting(database: StateDatabase, pending: service.PendingFile) -> None:
            self.names.append(Path(pending.file.path).name)
            original(database, pending)

        monkeypatch.setattr(service, "process_file", counting)


def test_a_second_run_skips_what_has_the_same_size_and_mtime(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(3):
        put(inbox, f"foto{number}.jpg")
    calls = Calls(monkeypatch)
    client = make_client()

    first = run_inventory(client)
    thumbnails = {name: item.id for name, item in rows(client).items()}
    second = run_inventory(client)

    assert (first["done"], first["total"]) == (0, 3)
    assert (second["done"], second["total"]) == (3, 3)
    assert len(calls.names) == 3
    assert {name: item.id for name, item in rows(client).items()} == thumbnails


def test_a_changed_file_is_processed_again(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(inbox, "muda.jpg", image_bytes((64, 48)))
    put(inbox, "igual.jpg")
    calls = Calls(monkeypatch)
    client = make_client()
    run_inventory(client)
    first = rows(client)["muda.jpg"]
    calls.names.clear()

    put(inbox, "muda.jpg", image_bytes((200, 100), taken="2024:01:31 15:30:00"))
    run_inventory(client)

    assert calls.names == ["muda.jpg"]
    changed = rows(client)["muda.jpg"]
    assert changed.id == first.id
    assert (changed.size, changed.sha256, changed.date_source) != (
        first.size,
        first.sha256,
        first.date_source,
    )
    assert thumbnail(client, changed.id).size == (200, 100)


def test_stopping_in_the_middle_and_running_again_does_only_what_is_missing(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(4):
        put(inbox, f"foto{number}.jpg")
    holder: dict[str, TestClient] = {}
    original = service.process_file
    calls: list[str] = []

    def stopping(database: StateDatabase, pending: service.PendingFile) -> None:
        calls.append(Path(pending.file.path).name)
        original(database, pending)
        if len(calls) == 1:
            holder["client"].post("/api/jobs/stop", headers=ORIGIN)

    monkeypatch.setattr(service, "process_file", stopping)
    client = make_client()
    holder["client"] = client

    run_inventory(client)

    assert sorted(rows(client)) == ["foto0.jpg"]
    assert client.get("/api/jobs/current").json() is None
    database: StateDatabase = client.app.state.database  # type: ignore[attr-defined]
    with database.session() as session:
        stopped = session.query(Job).one()
        assert (stopped.status, stopped.done, stopped.total) == ("stopped", 1, 4)

    resumed = run_inventory(client)

    assert (resumed["done"], resumed["total"]) == (1, 4)
    assert calls == ["foto0.jpg", "foto1.jpg", "foto2.jpg", "foto3.jpg"]
    assert len(rows(client)) == 4


# --- arquivo que sumiu ----------------------------------------------------------------------


def test_a_file_that_left_the_inbox_is_marked_missing_and_keeps_its_row(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(inbox, "fica.jpg")
    gone = put(inbox, "some.jpg")
    calls = Calls(monkeypatch)
    client = make_client()
    run_inventory(client)
    gone_content = gone.read_bytes()
    gone_mtime = gone.stat().st_mtime_ns
    gone.unlink()

    run_inventory(client)

    assert rows(client)["some.jpg"].missing is True
    assert rows(client)["fica.jpg"].missing is False
    summary = client.get(SUMMARY).json()
    assert (summary["photos"], summary["missing"]) == (1, 1)

    # Volta igual ao que era: a linha reaparece sem reprocessar.
    gone.write_bytes(gone_content)
    os.utime(gone, ns=(gone_mtime, gone_mtime))
    calls.names.clear()
    run_inventory(client)

    assert rows(client)["some.jpg"].missing is False
    assert calls.names == []


def test_what_is_outside_the_scanned_folder_is_not_marked_missing(
    make_client, inbox: Path, app_dirs: Path
) -> None:
    put(inbox, "foto.jpg")
    client = make_client()
    run_inventory(client)
    other = app_dirs / "Outra"
    other.mkdir()
    save_config(AppConfig(paths=PathsConfig(inbox=str(other))))

    run_inventory(client)

    assert rows(client)["foto.jpg"].missing is False


# --- as rotas -------------------------------------------------------------------------------


def test_the_summary_counts_photos_videos_and_others(make_client, inbox: Path) -> None:
    put(inbox, "a.jpg")
    put(inbox, "b.png")
    put(inbox, "c.mp4", b"video")
    put(inbox, "d.txt", b"texto")
    client = make_client()
    assert client.get(SUMMARY).json() == {
        "photos": 0,
        "videos": 0,
        "others": 0,
        "failed": 0,
        "missing": 0,
        "running": False,
        "duplicates": None,
    }

    run_inventory(client)

    # O "vídeo" não é um vídeo de verdade: o FFmpeg não o lê, e ele fica como não lido. As duas
    # fotos têm os mesmos bytes, então a segunda é duplicata exata da primeira.
    assert client.get(SUMMARY).json() == {
        "photos": 2,
        "videos": 1,
        "others": 1,
        "failed": 1,
        "missing": 0,
        "running": False,
        "duplicates": {
            "groups": 1,
            "copies": 1,
            "exact_in_library": 0,
            "exact_in_inbox": 1,
            "perceptual": 0,
            "new": 1,
            "library_compared": False,
        },
    }


def test_a_second_inventory_waits_in_the_queue_and_a_third_is_the_same_task(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(inbox, "foto.jpg")
    entered, release = threading.Event(), threading.Event()
    original = service.process_file

    def blocked(database: StateDatabase, pending: service.PendingFile) -> None:
        entered.set()
        release.wait(10)
        original(database, pending)

    monkeypatch.setattr(service, "process_file", blocked)
    client = make_client()
    assert client.post(RUN, headers=ORIGIN).status_code == 200
    assert entered.wait(10)

    second = client.post(RUN, headers=ORIGIN)
    third = client.post(RUN, headers=ORIGIN)

    assert second.status_code == 200
    assert (second.json()["status"], second.json()["total"]) == ("queued", None)
    assert third.json()["queue_id"] == second.json()["queue_id"]
    overview = client.get("/api/jobs").json()
    assert overview["running"]["kind"] == "inventory"
    assert len(overview["queued"]) == 1
    assert client.get(SUMMARY).json()["running"] is True
    release.set()
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]
    assert client.get(SUMMARY).json()["running"] is False
    # Os dois inventários rodaram, um depois do outro.
    assert [job["status"] for job in client.get("/api/jobs").json()["recent"]] == ["done", "done"]


def test_a_queued_task_is_taken_out_of_the_queue_by_the_route(
    make_client, inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(inbox, "foto.jpg")
    entered, release = threading.Event(), threading.Event()
    original = service.process_file

    def blocked(database: StateDatabase, pending: service.PendingFile) -> None:
        entered.set()
        release.wait(10)
        original(database, pending)

    monkeypatch.setattr(service, "process_file", blocked)
    client = make_client()
    client.post(RUN, headers=ORIGIN)
    assert entered.wait(10)
    queued = client.post(RUN, headers=ORIGIN).json()

    removed = client.delete(f"/api/jobs/queue/{queued['queue_id']}", headers=ORIGIN)
    again = client.delete(f"/api/jobs/queue/{queued['queue_id']}", headers=ORIGIN)

    assert removed.status_code == 200
    assert removed.json()["queued"] == []
    assert again.status_code == 404
    assert client.delete(f"/api/jobs/queue/{queued['queue_id']}").status_code == 403
    release.set()
    client.app.state.jobs.wait(10)  # type: ignore[attr-defined]
    assert [job["status"] for job in client.get("/api/jobs").json()["recent"]] == ["done"]


def test_the_run_route_asks_for_the_origin(make_client, inbox: Path) -> None:
    assert make_client().post(RUN).status_code == 403
    assert make_client().post(RUN, headers={"Origin": "http://outro.test"}).status_code == 403


def test_without_an_inbox_the_run_is_refused(make_client, app_dirs: Path) -> None:
    client = make_client()
    assert client.post(RUN, headers=ORIGIN).status_code == 400

    save_config(AppConfig(paths=PathsConfig(inbox=str(app_dirs / "nao_existe"))))
    response = client.post(RUN, headers=ORIGIN)

    assert response.status_code == 400
    assert "não existe" in response.json()["detail"]
