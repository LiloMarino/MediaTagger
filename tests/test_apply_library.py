import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.apply import service
from backend.config import load_config, save_config
from backend.inventory.models import InventoryItem
from backend.trash.service import trash_dir
from helpers import ORIGIN, add_album, add_image, digikam_connection, image_bytes
from test_apply import (
    PREVIEW,
    RUNS,
    WRITE,
    SpyTool,
    approved,
    last_run,
    library_of,
    library_sidecar_of,
    make_review,
    media_of,
    operations,
    preview,
    seed,
    set_taken_at,
    sha,
    sidecar_of,
    undo,
    wait,
    writes_of,
)
from test_review import PRAIA, SERRA, Review

pytestmark = pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")

CHECK = "/api/apply/check"
SAME_CONTENT = image_bytes((80, 60))


@pytest.fixture
def review(client: TestClient, app_dirs: Path) -> Review:
    return make_review(client, app_dirs)


def folder_of(review: Review, name: str) -> Path:
    return review.inbox.folder.parent / name


def trashed(run_id: int, relative: str) -> Path:
    """Onde a mídia de `relative` fica na lixeira depois da execução `run_id`."""
    return trash_dir() / str(run_id) / relative


def rejected(review: Review, name: str, year: int = 2024) -> int:
    item = review.photo(name)
    set_taken_at(review, item, datetime(year, 3, 1, 9, 0))
    review.act("reject", review.ids(item))
    return item


def apply_now(client: TestClient) -> dict[str, Any]:
    data = preview(client)
    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    wait(client)
    return data


def register_library(review: Review) -> None:
    """A pasta de 2024 como álbum da Biblioteca, que já é a raiz do digiKam da entrada sintética."""
    with digikam_connection(review.inbox.digikam) as connection:
        add_album(connection, 2, 1, "/2024")


def item_missing(review: Review, item: int) -> bool:
    with review.database.session() as session:
        row = session.get(InventoryItem, item)
        assert row is not None
        return row.missing


# --- prévia ------------------------------------------------------------------------------------


def test_the_preview_counts_the_library_by_year_and_the_rejected(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [], datetime(2023, 12, 31, 23, 0))
    approved(review, "c.jpg", [])
    rejected(review, "r.jpg")

    library = preview(client)["library"]

    assert Path(library["library_folder"]) == folder_of(review, "Biblioteca")
    assert (library["approved"], library["to_library"]) == (3, 3)
    assert library["without_date"] == 0
    assert library["years"] == [
        {"year": 2023, "media_count": 1},
        {"year": 2024, "media_count": 2},
    ]
    assert library["rejected"] == 1
    assert library["collisions"] == []


def test_the_preview_lists_the_names_that_already_exist_at_the_destination(
    client: TestClient, review: Review
) -> None:
    approved(review, "igual.jpg", [])
    approved(review, "outra.jpg", [])
    approved(review, "livre.jpg", [])
    library_of(review, "igual.jpg").parent.mkdir(parents=True)
    library_of(review, "igual.jpg").write_bytes(SAME_CONTENT)
    library_of(review, "outra.jpg").write_bytes(b"outro conteudo")

    library = preview(client)["library"]

    assert library["to_library"] == 1
    assert library["years"] == [{"year": 2024, "media_count": 1}]
    assert {(item["relative"], item["same_content"]) for item in library["collisions"]} == {
        ("igual.jpg", True),
        ("outra.jpg", False),
    }


def test_the_photos_count_is_the_distinct_photos_the_execution_touches(
    client: TestClient, review: Review
) -> None:
    approved(review, "tag.jpg", [PRAIA])
    approved(review, "semtag.jpg", [])
    approved(review, "outra.jpg", [])
    rejected(review, "r.jpg")
    library_of(review, "outra.jpg").parent.mkdir(parents=True)
    library_of(review, "outra.jpg").write_bytes(b"outro conteudo")

    data = preview(client)

    # tag.jpg (escrita e movimentação), semtag.jpg e r.jpg; outra.jpg fica na entrada.
    assert data["photos"] == 3
    assert data["sidecars"]["to_create"] == 1


def test_the_same_content_collision_counts_because_the_copy_goes_to_the_trash(
    client: TestClient, review: Review
) -> None:
    approved(review, "igual.jpg", [])
    library_of(review, "igual.jpg").parent.mkdir(parents=True)
    library_of(review, "igual.jpg").write_bytes(SAME_CONTENT)

    assert preview(client)["photos"] == 1


def test_an_approved_media_without_a_date_is_counted_and_stays(
    client: TestClient, review: Review
) -> None:
    undated = review.photo("sem-data.jpg", undated=True)
    review.act("approve", review.ids(undated))
    approved(review, "a.jpg", [])

    data = preview(client)["library"]

    assert (data["approved"], data["without_date"], data["to_library"]) == (2, 1, 1)
    apply_now(client)
    assert media_of(review, "sem-data.jpg").exists()
    assert library_of(review, "a.jpg").exists()
    assert not item_missing(review, undated)


def test_the_execution_refuses_when_no_photo_would_be_touched(
    client: TestClient, review: Review
) -> None:
    approved(review, "outra.jpg", [])
    library_of(review, "outra.jpg").parent.mkdir(parents=True)
    library_of(review, "outra.jpg").write_bytes(b"outro conteudo")
    data = preview(client)

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)

    assert response.status_code == 400
    assert response.json()["detail"] == "Não há nada a aplicar."


def test_the_fingerprint_changes_when_the_disk_changes_and_the_execution_is_a_409(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [])
    data = preview(client)
    library_of(review, "a.jpg").parent.mkdir(parents=True)
    library_of(review, "a.jpg").write_bytes(b"chegou depois")

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)

    assert response.status_code == 409
    body = response.json()
    assert body["preview"]["fingerprint"] != data["fingerprint"]
    assert body["preview"]["library"]["collisions"][0]["same_content"] is False
    assert media_of(review, "a.jpg").exists()
    assert client.get(RUNS).json() == []


def test_the_preview_without_the_library_folder_points_to_the_configuration(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [])
    config = load_config()
    config.paths.library = ""
    save_config(config)

    response = client.post(PREVIEW, headers=ORIGIN)

    assert response.status_code == 400
    assert "Biblioteca" in response.json()["detail"]


# --- execução ----------------------------------------------------------------------------------


def test_the_media_goes_to_the_year_folder_with_the_sidecar_arriving_first(
    client: TestClient, review: Review
) -> None:
    (review.inbox.folder / "Fotos ç").mkdir()
    approved(review, "Fotos ç/festa.jpg", [])
    approved(review, "Fotos ç/festa2.jpg", ["Evento/Aniversário"])
    before = sha(media_of(review, "Fotos ç/festa2.jpg"))

    apply_now(client)

    run = last_run(client)
    assert run["status"] == "done"
    assert library_of(review, "festa2.jpg").exists()
    assert sha(library_of(review, "festa2.jpg")) == before
    assert not media_of(review, "Fotos ç/festa2.jpg").exists()
    assert library_sidecar_of(review, "festa2.jpg").exists()
    assert not sidecar_of(review, "Fotos ç/festa2.jpg").exists()
    # O sidecar entra no diário, e chega, antes da mídia.
    done = [o for o in operations(client, run["id"]) if o.status == "done"]
    order = {(o.role, Path(o.source).name): o.id for o in done}
    assert order["sidecar_write", "festa2.jpg.xmp"] < order["sidecar", "festa2.jpg.xmp"]
    assert order["sidecar", "festa2.jpg.xmp"] < order["media", "festa2.jpg"]


def test_an_approved_video_goes_to_the_year_folder_with_its_own_sidecar_arriving_first(
    client: TestClient, review: Review
) -> None:
    item = review.inbox.add(
        review.database,
        "filme.mp4",
        kind="video",
        duration=1,
        taken_at=datetime(2024, 6, 15, 10, 0),
    )
    review.answer(item, "suggestion", [PRAIA])
    review.act("approve", review.ids(item))
    before = sha(media_of(review, "filme.mp4"))

    apply_now(client)

    run = last_run(client)
    assert run["status"] == "done"
    assert sha(library_of(review, "filme.mp4")) == before
    assert not media_of(review, "filme.mp4").exists()
    sidecar = library_sidecar_of(review, "filme.mp4")
    assert sidecar.name == "filme.mp4.xmp" and sidecar.exists()
    assert PRAIA in sidecar.read_text(encoding="utf-8")
    done = [o for o in operations(client, run["id"]) if o.status == "done"]
    order = {(o.role, Path(o.source).name): o.id for o in done}
    assert order["sidecar_write", "filme.mp4.xmp"] < order["sidecar", "filme.mp4.xmp"]
    assert order["sidecar", "filme.mp4.xmp"] < order["media", "filme.mp4"]


def test_an_approved_media_without_tags_goes_without_a_new_sidecar_and_takes_the_old_one(
    client: TestClient, review: Review
) -> None:
    approved(review, "velho.jpg", [])
    approved(review, "novo.jpg", [])
    seed(
        client,
        media_of(review, "velho.jpg"),
        sidecar_of(review, "velho.jpg"),
        "-XMP-xmp:Rating=3",
    )
    before = sha(sidecar_of(review, "velho.jpg"))

    apply_now(client)

    assert sha(library_sidecar_of(review, "velho.jpg")) == before
    assert not sidecar_of(review, "velho.jpg").exists()
    assert library_of(review, "novo.jpg").exists()
    assert not library_sidecar_of(review, "novo.jpg").exists()
    assert writes_of(client, last_run(client)["id"]) == []


def test_the_rejected_go_to_the_trash_in_the_inbox_layout_with_the_sidecar(
    client: TestClient, review: Review
) -> None:
    (review.inbox.folder / "Fotos ç").mkdir()
    item = rejected(review, "Fotos ç/r.jpg")
    approved(review, "a.jpg", [])
    sidecar_of(review, "Fotos ç/r.jpg").write_bytes(b"tags")

    apply_now(client)

    run_id = last_run(client)["id"]
    assert trashed(run_id, str(Path("Fotos ç") / "r.jpg")).exists()
    assert trashed(run_id, str(Path("Fotos ç") / "r.jpg.xmp")).read_bytes() == b"tags"
    assert not media_of(review, "Fotos ç/r.jpg").exists()
    assert item_missing(review, item)
    assert library_of(review, "a.jpg").exists()


def test_restoring_a_rejected_photo_from_the_trash_puts_it_back_to_review(
    client: TestClient, review: Review
) -> None:
    item = rejected(review, "r.jpg")
    approved(review, "a.jpg", [])
    apply_now(client)
    run_id = last_run(client)["id"]
    assert trashed(run_id, "r.jpg").exists()

    contents = client.get("/api/trash/items").json()
    ids = [entry["operation_id"] for group in contents["groups"] for entry in group["items"]]
    assert len(ids) == 1
    body = {"operation_ids": ids}
    restore_preview = client.post("/api/trash/restore/preview", json=body, headers=ORIGIN).json()
    restored = client.post(
        "/api/trash/restore",
        json={**body, "fingerprint": restore_preview["fingerprint"]},
        headers=ORIGIN,
    )
    assert restored.status_code == 200, restored.text
    wait(client)

    assert media_of(review, "r.jpg").exists()
    assert not item_missing(review, item)
    assert item not in review.outcome().rejected
    states = {
        name: state
        for group in review.groups()
        for name, state in review.states(group["key"]).items()
    }
    assert states["r.jpg"] == "to_review"
    assert preview(client)["library"]["rejected"] == 0


@pytest.mark.parametrize(
    ("content", "expected"),
    [(SAME_CONTENT, "trash"), (b"outro conteudo", "inbox")],
)
def test_a_name_that_appears_at_the_destination_during_the_execution_is_never_overwritten(
    client: TestClient, review: Review, content: bytes, expected: str
) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [])
    target = library_of(review, "b.jpg")

    def before(args: list[str]) -> None:
        if "-overwrite_original" in args:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)

    client.app.state.exiftool = SpyTool(client.app.state.exiftool, before)  # type: ignore[attr-defined]

    apply_now(client)

    run_id = last_run(client)["id"]
    assert target.read_bytes() == content
    assert library_of(review, "a.jpg").exists()
    assert trashed(run_id, "b.jpg").exists() == (expected == "trash")
    assert media_of(review, "b.jpg").exists() == (expected == "inbox")
    if expected == "inbox":
        report = client.get(f"{RUNS}/{run_id}/report").json()
        (issue,) = report["issues"]
        assert issue["source"] == str(media_of(review, "b.jpg"))


def test_the_moved_media_is_missing_in_the_inventory_and_comes_back_with_the_undo(
    client: TestClient, review: Review
) -> None:
    item = approved(review, "a.jpg", [])

    apply_now(client)
    assert item_missing(review, item)
    undo(client, last_run(client)["id"])

    assert not item_missing(review, item)
    assert media_of(review, "a.jpg").exists()


def test_the_undo_of_the_whole_run_returns_media_and_sidecars_byte_for_byte(
    client: TestClient, review: Review
) -> None:
    approved(review, "tag.jpg", [PRAIA])
    approved(review, "sem.jpg", [])
    rejected(review, "r.jpg")
    seed(
        client,
        media_of(review, "tag.jpg"),
        sidecar_of(review, "tag.jpg"),
        "-XMP-xmp:Rating=2",
    )
    seed(
        client,
        media_of(review, "sem.jpg"),
        sidecar_of(review, "sem.jpg"),
        "-XMP-xmp:Rating=4",
    )
    names = ["tag.jpg", "sem.jpg", "r.jpg"]
    media_before = {name: sha(media_of(review, name)) for name in names}
    sidecars_before = {name: sha(sidecar_of(review, name)) for name in names[:2]}

    apply_now(client)
    run_id = last_run(client)["id"]
    assert not media_of(review, "tag.jpg").exists()
    undo(client, run_id)

    assert {name: sha(media_of(review, name)) for name in names} == media_before
    assert {name: sha(sidecar_of(review, name)) for name in names[:2]} == sidecars_before
    assert not library_of(review, "tag.jpg").exists()
    assert not library_sidecar_of(review, "tag.jpg").exists()
    assert not trashed(run_id, "r.jpg").exists()
    assert last_run(client)["status"] == "done"


def test_stopping_between_the_moves_keeps_what_was_moved_and_the_rest_can_follow(
    client: TestClient, review: Review, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("a.jpg", "b.jpg", "c.jpg"):
        approved(review, name, [])
    real = service.mark_moved

    def stop_after_the_first(database: Any, item_id: int) -> None:
        real(database, item_id)
        client.app.state.jobs.request_stop()  # type: ignore[attr-defined]

    monkeypatch.setattr(service, "mark_moved", stop_after_the_first)

    apply_now(client)

    assert last_run(client)["status"] == "stopped"
    assert library_of(review, "a.jpg").exists()
    assert media_of(review, "b.jpg").exists() and media_of(review, "c.jpg").exists()

    monkeypatch.setattr(service, "mark_moved", real)
    apply_now(client)

    assert last_run(client)["status"] == "done"
    assert all(library_of(review, name).exists() for name in ("a.jpg", "b.jpg", "c.jpg"))


# --- conferir ----------------------------------------------------------------------------------


def test_the_check_tells_what_digikam_has_what_it_lacks_and_which_tags_are_missing(
    client: TestClient, review: Review
) -> None:
    register_library(review)
    approved(review, "ok.jpg", [PRAIA])
    approved(review, "falta.jpg", [PRAIA])
    approved(review, "sem-tag.jpg", [SERRA])
    approved(review, "caixa.jpg", [])
    rejected(review, "r.jpg")
    apply_now(client)
    with digikam_connection(review.inbox.digikam) as connection:
        add_image(connection, 1, 2, "ok.jpg", 4)
        add_image(connection, 2, 2, "sem-tag.jpg", 4)
        add_image(connection, 3, 2, "CAIXA.JPG")

    response = client.get(CHECK)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["checked"], body["ok"]) == (4, 2)
    assert body["not_found"] == [str(Path("2024") / "falta.jpg")]
    ((missing,),) = [[item] for item in body["missing_tags"]]
    assert missing["relative_path"] == str(Path("2024") / "sem-tag.jpg")
    assert missing["tags"] == [SERRA]


def test_the_check_needs_a_run_that_was_not_undone(client: TestClient, review: Review) -> None:
    register_library(review)
    approved(review, "a.jpg", [])

    assert client.get(CHECK).status_code == 404

    apply_now(client)
    assert client.get(CHECK).json()["checked"] == 1
    undo(client, last_run(client)["id"])

    assert client.get(CHECK).status_code == 404


def test_the_check_without_the_digikam_database_points_to_the_configuration(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [])
    apply_now(client)
    review.inbox.save_config(digikam=False)
    config = load_config()
    config.paths.library = str(folder_of(review, "Biblioteca"))
    save_config(config)

    response = client.get(CHECK)

    assert response.status_code == 400
    assert "Configuração" in response.json()["detail"]
