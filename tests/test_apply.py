import hashlib
import json
import shutil
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.config import load_config, save_config, state_dir
from backend.inventory.models import InventoryItem
from backend.journal import JournalOperation, classify_sidecar_undo
from backend.xmp import ExifTool, ExifToolOutput, XmpError, create_sidecar
from helpers import ORIGIN
from test_review import PRAIA, SERRA, Review, make_inbox

pytestmark = pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")

PREVIEW = "/api/apply/preview"
WRITE = "/api/apply"
RUNS = "/api/history/runs"
LIST_FIELDS = (
    "XMP-digiKam:TagsList",
    "XMP-lr:HierarchicalSubject",
    "XMP-mediapro:CatalogSets",
    "XMP-microsoft:LastKeywordXMP",
    "XMP-dc:Subject",
)
ANIVERSARIO = "Evento/Aniversário"


class SpyTool:
    """O exiftool de verdade com um gancho: `before` vê cada comando antes de ele rodar."""

    def __init__(self, real: ExifTool, before: Any = None) -> None:
        self.real = real
        self.before = before

    def executable(self) -> str:
        return self.real.executable()

    def run(self, args: Sequence[str]) -> ExifToolOutput:
        if self.before is not None:
            self.before(list(args))
        return self.real.run(args)

    def close(self) -> None:
        self.real.close()


TAKEN_AT = datetime(2024, 6, 15, 10, 0)


def make_review(client: TestClient, root: Path) -> Review:
    """A revisão sintética com a Biblioteca configurada em `Biblioteca`, ao lado da entrada."""
    inbox = make_inbox(root)
    config = load_config()
    config.paths.library = str(root / "Biblioteca")
    save_config(config)
    return Review(client, inbox)


@pytest.fixture
def review(client: TestClient, app_dirs: Path) -> Review:
    return make_review(client, app_dirs)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def media_of(review: Review, name: str) -> Path:
    return review.inbox.folder / name


def sidecar_of(review: Review, name: str) -> Path:
    return Path(f"{media_of(review, name)}.xmp")


def library_of(review: Review, name: str, year: int = 2024) -> Path:
    """Onde a mídia fica depois de aplicar: a pasta do ano na Biblioteca, com o nome de chegada."""
    return Path(load_config().paths.library) / str(year) / Path(name).name


def library_sidecar_of(review: Review, name: str, year: int = 2024) -> Path:
    return Path(f"{library_of(review, name, year)}.xmp")


def set_taken_at(review: Review, item: int, taken_at: datetime) -> None:
    with review.database.session() as session:
        row = session.get(InventoryItem, item)
        assert row is not None
        row.taken_at = taken_at
        session.commit()


def approved(review: Review, name: str, tags: list[str], taken_at: datetime = TAKEN_AT) -> int:
    item = review.photo(name, tags=tags)
    set_taken_at(review, item, taken_at)
    review.act("approve", review.ids(item))
    return item


def tool(client: TestClient) -> Any:
    return client.app.state.exiftool  # type: ignore[attr-defined]


def preview(client: TestClient) -> dict[str, Any]:
    response = client.post(PREVIEW, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()


def wait(client: TestClient) -> None:
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]


def write(client: TestClient) -> dict[str, Any]:
    data = preview(client)
    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    wait(client)
    return response.json()


def last_run(client: TestClient) -> dict[str, Any]:
    return client.get(RUNS).json()[0]


def fields(client: TestClient, sidecar: Path) -> dict[str, Any]:
    names = [f"-{name}" for name in (*LIST_FIELDS, "XMP-acdsee:Categories", "XMP-xmp:Rating")]
    output = tool(client).run(["-j", *names, str(sidecar)]).stdout
    record = json.loads(output)[0]
    return {
        key: (
            [value]
            if key in ("TagsList", "HierarchicalSubject", "CatalogSets", "Subject")
            and not isinstance(value, list)
            else value
        )
        for key, value in record.items()
    }


def seed(client: TestClient, media: Path, sidecar: Path, *arguments: str) -> None:
    """Um sidecar que já existe, com os campos que o teste pede."""
    create_sidecar(tool(client), str(media), str(sidecar))
    tool(client).run(["-overwrite_original", *arguments, str(sidecar)])


def operations(client: TestClient, run_id: int) -> list[JournalOperation]:
    with client.app.state.database.session() as session:  # type: ignore[attr-defined]
        return list(
            session.query(JournalOperation).filter_by(run_id=run_id).order_by(JournalOperation.id)
        )


def writes_of(client: TestClient, run_id: int) -> list[JournalOperation]:
    return [o for o in operations(client, run_id) if o.role == "sidecar_write"]


def undo(client: TestClient, run_id: int) -> dict[str, Any]:
    data = client.post(f"{RUNS}/{run_id}/undo/preview", headers=ORIGIN).json()
    response = client.post(
        f"{RUNS}/{run_id}/undo", json={"fingerprint": data["fingerprint"]}, headers=ORIGIN
    )
    assert response.status_code == 200, response.text
    wait(client)
    return data


# --- prévia ------------------------------------------------------------------------------------


def test_the_preview_counts_each_kind_of_media_and_marks_new_tags(
    client: TestClient, review: Review
) -> None:
    approved(review, "nasce.jpg", [PRAIA])
    gains = approved(review, "ganha.jpg", [PRAIA, SERRA])
    complete = approved(review, "completa.jpg", [PRAIA])
    approved(review, "sem-tag.jpg", [])
    approved(review, "nova.jpg", [ANIVERSARIO])
    seed(
        client,
        media_of(review, "ganha.jpg"),
        sidecar_of(review, "ganha.jpg"),
        f"-XMP-digiKam:TagsList={PRAIA}",
    )
    seed(
        client,
        media_of(review, "completa.jpg"),
        sidecar_of(review, "completa.jpg"),
        f"-XMP-digiKam:TagsList={PRAIA}",
    )
    assert gains != complete

    data = preview(client)

    assert data["sidecars"] == {
        "approved": 5,
        "to_create": 2,
        "to_update": 1,
        "already_complete": 1,
        "without_tags": 1,
        "tags": [
            {"tag": ANIVERSARIO, "media_count": 1, "is_new": True},
            {"tag": PRAIA, "media_count": 1, "is_new": False},
            {"tag": SERRA, "media_count": 1, "is_new": False},
        ],
    }
    assert not sidecar_of(review, "nasce.jpg").exists()
    assert not sidecar_of(review, "sem-tag.jpg").exists()


def test_the_preview_without_the_exiftool_explains_how_to_install_it(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    client.app.state.exiftool = ExifTool(locate=lambda: None)  # type: ignore[attr-defined]

    response = client.post(PREVIEW, headers=ORIGIN)

    assert response.status_code == 400
    assert "Diagnóstico" in response.json()["detail"]


def test_the_preview_without_the_digikam_database_is_a_400(
    client: TestClient, review: Review
) -> None:
    review.inbox.save_config(digikam=False)

    assert client.post(PREVIEW, headers=ORIGIN).status_code == 400


# --- gravação ----------------------------------------------------------------------------------


def test_a_new_sidecar_gets_the_six_fields_and_the_media_is_untouched(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    before = sha(media_of(review, "a.jpg"))

    write(client)

    assert fields(client, library_sidecar_of(review, "a.jpg")) == {
        "SourceFile": str(library_sidecar_of(review, "a.jpg")).replace("\\", "/"),
        "TagsList": [PRAIA],
        "HierarchicalSubject": ["Lugar|Praia"],
        "CatalogSets": ["Lugar|Praia"],
        "LastKeywordXMP": PRAIA,
        "Subject": ["Praia"],
        "Categories": (
            '<Categories><Category Assigned="0">Lugar<Category Assigned="1">Praia</Category>'
            "</Category></Categories>"
        ),
    }
    assert sha(library_of(review, "a.jpg")) == before
    assert last_run(client)["status"] == "done"


def test_accents_in_the_folder_and_in_the_tag_reach_the_sidecar(
    client: TestClient, review: Review
) -> None:
    (review.inbox.folder / "Fotos ç").mkdir()
    approved(review, "Fotos ç/festa.jpg", [ANIVERSARIO])

    write(client)

    result = fields(client, library_sidecar_of(review, "Fotos ç/festa.jpg"))
    assert result["TagsList"] == [ANIVERSARIO]
    assert result["Subject"] == ["Aniversário"]
    assert result["HierarchicalSubject"] == ["Evento|Aniversário"]


def test_a_new_sidecar_inherits_the_xmp_embedded_in_the_media(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    tool(client).run(["-overwrite_original", "-XMP-xmp:Rating=3", str(media_of(review, "a.jpg"))])

    write(client)

    assert fields(client, library_sidecar_of(review, "a.jpg"))["Rating"] == 3


def test_appending_keeps_foreign_fields_and_never_duplicates(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA, SERRA])
    seed(
        client,
        media_of(review, "a.jpg"),
        sidecar_of(review, "a.jpg"),
        "-XMP-xmp:Rating=4",
        f"-XMP-digiKam:TagsList={PRAIA}",
        "-XMP-lr:HierarchicalSubject=Lugar|Praia",
        "-XMP-dc:Subject=Praia",
        "-XMP-dc:Subject=Outro",
    )

    write(client)

    result = fields(client, library_sidecar_of(review, "a.jpg"))
    assert result["Rating"] == 4
    assert sorted(result["TagsList"]) == [PRAIA, SERRA]
    assert sorted(result["HierarchicalSubject"]) == ["Lugar|Praia", "Lugar|Serra"]
    assert sorted(result["Subject"]) == ["Outro", "Praia", "Serra"]


def test_the_categories_are_merged_with_the_existing_ones(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    existing = (
        '<Categories><Category Assigned="1">Lugar<Category Assigned="1">Serra</Category>'
        "</Category></Categories>"
    )
    seed(
        client,
        media_of(review, "a.jpg"),
        sidecar_of(review, "a.jpg"),
        f"-XMP-acdsee:Categories={existing}",
    )

    write(client)

    assert fields(client, library_sidecar_of(review, "a.jpg"))["Categories"] == (
        '<Categories><Category Assigned="1">Lugar<Category Assigned="1">Serra</Category>'
        '<Category Assigned="1">Praia</Category></Category></Categories>'
    )


def test_a_media_that_already_has_every_tag_is_not_written(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [SERRA])
    seed(
        client,
        media_of(review, "a.jpg"),
        sidecar_of(review, "a.jpg"),
        f"-XMP-digiKam:TagsList={PRAIA}",
    )
    before = sha(sidecar_of(review, "a.jpg"))

    write(client)

    assert sha(library_sidecar_of(review, "a.jpg")) == before
    writes = [o for o in operations(client, last_run(client)["id"]) if o.role == "sidecar_write"]
    assert len(writes) == 1


def test_nothing_to_apply_is_a_400(client: TestClient, review: Review) -> None:
    review.photo("a.jpg")
    data = preview(client)

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)

    assert response.status_code == 400


def test_a_sidecar_changed_after_the_preview_is_a_409_with_the_new_preview(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA, SERRA])
    seed(client, media_of(review, "a.jpg"), sidecar_of(review, "a.jpg"), "-XMP-xmp:Rating=1")
    data = preview(client)
    tool(client).run(["-overwrite_original", "-XMP-xmp:Rating=5", str(sidecar_of(review, "a.jpg"))])
    changed = sha(sidecar_of(review, "a.jpg"))

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)

    assert response.status_code == 409
    body = response.json()
    assert body["preview"]["fingerprint"] != data["fingerprint"]
    assert "mudou" in body["detail"]
    assert sha(sidecar_of(review, "a.jpg")) == changed
    assert client.get(RUNS).json() == []


def test_a_stale_fingerprint_is_a_409_even_when_the_approvals_change(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    data = preview(client)
    approved(review, "b.jpg", [SERRA])

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)

    assert response.status_code == 409
    assert response.json()["preview"]["sidecars"]["to_create"] == 2


# --- diário ------------------------------------------------------------------------------------


def test_the_operation_is_pending_and_the_backup_exists_before_the_sidecar_changes(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    sidecar = sidecar_of(review, "a.jpg")
    seed(client, media_of(review, "a.jpg"), sidecar, "-XMP-xmp:Rating=2")
    original = sha(sidecar)
    seen: list[tuple[str, str | None, str | None]] = []

    def before(args: list[str]) -> None:
        if "-overwrite_original" in args and str(sidecar) in args:
            (operation,) = operations(client, last_run(client)["id"])
            backup = operation.backup_path
            seen.append((operation.status, backup, sha(Path(backup)) if backup else None))

    client.app.state.exiftool = SpyTool(tool(client), before)  # type: ignore[attr-defined]

    write(client)

    ((status, backup, backup_sha),) = seen
    assert status == "pending"
    assert backup_sha == original
    run_id = last_run(client)["id"]
    assert backup == str(
        state_dir() / "backups" / str(run_id) / f"{operations(client, run_id)[0].id}.xmp"
    )
    (operation,) = writes_of(client, run_id)
    assert (operation.role, operation.status) == ("sidecar_write", "done")
    assert operation.source == operation.destination == str(sidecar)
    assert operation.sha256 == sha(library_sidecar_of(review, "a.jpg"))
    assert operation.sha256 != original


def test_a_new_sidecar_has_no_backup(client: TestClient, review: Review) -> None:
    approved(review, "a.jpg", [PRAIA])

    write(client)

    (operation,) = writes_of(client, last_run(client)["id"])
    assert operation.backup_path is None
    assert operation.sha256 == sha(library_sidecar_of(review, "a.jpg"))


def test_a_failure_on_one_media_is_recorded_and_the_others_continue(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [SERRA])

    def before(args: list[str]) -> None:
        if "-overwrite_original" in args and str(sidecar_of(review, "a.jpg")) in args:
            raise XmpError("o disco recusou")

    client.app.state.exiftool = SpyTool(tool(client), before)  # type: ignore[attr-defined]

    write(client)

    run_id = last_run(client)["id"]
    first, second = writes_of(client, run_id)
    assert (first.status, first.reason) == ("failed", "o disco recusou")
    assert second.status == "done"
    # A foto sem as tags no sidecar fica na entrada, com o motivo no relatório.
    assert media_of(review, "a.jpg").exists()
    assert not library_of(review, "a.jpg").exists()
    assert not sidecar_of(review, "a.jpg").exists()
    assert library_sidecar_of(review, "b.jpg").exists()
    assert last_run(client)["failed"] == 1
    issues = client.get(f"{RUNS}/{run_id}/report").json()["issues"]
    assert any(
        issue["role"] == "media" and "sidecar não tem todas as tags" in issue["reason"]
        for issue in issues
    )


def test_a_media_that_left_after_the_preview_is_skipped_with_the_reason(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [SERRA])
    data = preview(client)
    media_of(review, "a.jpg").unlink()

    response = client.post(WRITE, json={"fingerprint": data["fingerprint"]}, headers=ORIGIN)
    wait(client)

    assert response.status_code == 200
    first, second = writes_of(client, last_run(client)["id"])
    assert (first.status, first.reason) == ("skipped", "A mídia não está mais no lugar.")
    assert second.status == "done"


def test_stopping_between_media_keeps_what_was_written(client: TestClient, review: Review) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [SERRA])

    def before(args: list[str]) -> None:
        if "-overwrite_original" in args:
            client.app.state.jobs.request_stop()  # type: ignore[attr-defined]

    client.app.state.exiftool = SpyTool(tool(client), before)  # type: ignore[attr-defined]

    write(client)

    run = last_run(client)
    assert run["status"] == "stopped"
    (only,) = operations(client, run["id"])
    assert only.status == "done"
    assert sidecar_of(review, "a.jpg").exists()
    assert not sidecar_of(review, "b.jpg").exists()


def test_the_report_lists_each_written_sidecar(client: TestClient, review: Review) -> None:
    approved(review, "a.jpg", [PRAIA])
    approved(review, "b.jpg", [SERRA])

    write(client)

    run_id = last_run(client)["id"]
    report = client.get(f"{RUNS}/{run_id}/report").json()
    assert report["issues"] == []
    assert [item["source"] for item in report["written"]] == [
        str(sidecar_of(review, "a.jpg")),
        str(sidecar_of(review, "b.jpg")),
    ]
    assert {item["role"] for item in report["written"]} == {"sidecar_write"}
    assert [item["destination"] for item in report["moved"]] == [
        str(library_of(review, "a.jpg")),
        str(library_of(review, "b.jpg")),
    ]


# --- desfazer ----------------------------------------------------------------------------------


def test_undo_returns_the_previous_bytes_and_removes_the_sidecar_that_was_born(
    client: TestClient, review: Review
) -> None:
    approved(review, "existente.jpg", [PRAIA])
    approved(review, "nasce.jpg", [SERRA])
    existing = sidecar_of(review, "existente.jpg")
    seed(client, media_of(review, "existente.jpg"), existing, "-XMP-xmp:Rating=2")
    before = sha(existing)
    media_before = sha(media_of(review, "existente.jpg"))
    write(client)
    run_id = last_run(client)["id"]
    assert sha(library_sidecar_of(review, "existente.jpg")) != before

    steps = undo(client, run_id)["steps"]

    # Executa de trás para frente: as mídias e os sidecars voltam, depois as gravações se desfazem.
    assert {step["action"] for step in steps if step["role"] != "sidecar_write"} == {"restore"}
    assert [step["action"] for step in steps if step["role"] == "sidecar_write"] == [
        "restore_sidecar",
        "remove_sidecar",
    ]
    assert sha(existing) == before
    assert sha(media_of(review, "existente.jpg")) == media_before
    assert not sidecar_of(review, "nasce.jpg").exists()
    assert media_of(review, "nasce.jpg").exists()
    assert not library_of(review, "nasce.jpg").exists()
    undo_run = last_run(client)
    assert (undo_run["kind"], undo_run["status"]) == ("undo", "done")
    assert {o.status for o in operations(client, undo_run["id"])} == {"done"}
    assert client.get(RUNS).json()[1]["undone"] is True


def test_undo_with_a_changed_sidecar_is_a_conflict_and_leaves_the_file_alone(
    client: TestClient, review: Review
) -> None:
    approved(review, "a.jpg", [PRAIA])
    sidecar = sidecar_of(review, "a.jpg")
    write(client)
    run_id = last_run(client)["id"]
    landed = library_sidecar_of(review, "a.jpg")
    tool(client).run(["-overwrite_original", "-XMP-xmp:Rating=5", str(landed)])
    changed = sha(landed)

    steps = undo(client, run_id)["steps"]

    by_role = {step["role"]: step for step in steps}
    assert by_role["sidecar_write"]["action"] == "sidecar_changed"
    assert "mudou" in by_role["sidecar_write"]["message"]
    assert sha(landed if landed.exists() else sidecar) == changed
    skipped = [o for o in operations(client, last_run(client)["id"]) if o.status == "skipped"]
    assert [o.reason for o in skipped] == [by_role["sidecar_write"]["message"]]


def test_undo_without_the_backup_touches_nothing(client: TestClient, review: Review) -> None:
    approved(review, "a.jpg", [PRAIA])
    sidecar = sidecar_of(review, "a.jpg")
    seed(client, media_of(review, "a.jpg"), sidecar, "-XMP-xmp:Rating=2")
    write(client)
    run_id = last_run(client)["id"]
    (operation,) = writes_of(client, run_id)
    assert operation.backup_path is not None
    Path(operation.backup_path).unlink()
    written = sha(library_sidecar_of(review, "a.jpg"))

    steps = undo(client, run_id)["steps"]

    assert [step["action"] for step in steps if step["role"] == "sidecar_write"] == [
        "backup_missing"
    ]
    assert sha(sidecar) == written


def test_undo_of_an_interrupted_write_reads_the_disk(tmp_path: Path) -> None:
    sidecar = tmp_path / "a.jpg.xmp"
    backup = tmp_path / "backup.xmp"

    # Nasceu e a gravação não chegou a acontecer.
    assert classify_sidecar_undo(str(sidecar), "pending", None, None) == "already_back"
    # A cópia de segurança nem foi feita: o sidecar não foi tocado.
    sidecar.write_text("antes", encoding="utf-8")
    assert classify_sidecar_undo(str(sidecar), "pending", None, str(backup)) == "already_back"
    # A cópia existe e o sidecar ainda é igual a ela.
    backup.write_text("antes", encoding="utf-8")
    assert classify_sidecar_undo(str(sidecar), "pending", None, str(backup)) == "already_back"
    # A gravação mexeu no sidecar antes de o app morrer.
    sidecar.write_text("depois", encoding="utf-8")
    assert classify_sidecar_undo(str(sidecar), "pending", None, str(backup)) == "sidecar_changed"
