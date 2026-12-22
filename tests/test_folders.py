"""O modo sem o digiKam: o catálogo lido dos sidecars da Biblioteca, a lista de tags do app, a
Revisão que acrescenta e tira tags, as pastas do Aplicar e as duplicatas contra a Biblioteca."""

import json
import os
import shutil
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.apply.service import destination_folder, event_folder, folder_name
from backend.catalog import library_source
from backend.config import (
    AppConfig,
    ClassificationConfig,
    HdConfig,
    LibraryConfig,
    PathsConfig,
    load_config,
    save_config,
)
from backend.folders.catalog import read_folder_library
from backend.review.models import PhotoReview
from backend.state import StateDatabase
from backend.xmp import ExifTool, ExifToolOutput, append_tags, create_sidecar
from helpers import ORIGIN, image_bytes
from test_classification_batch import Inbox
from test_review import PRAIA, SERRA, Review, new_group

TAGS = "/api/tags"
NATAL = "Evento/Natal"


class FakeExifTool:
    """O exiftool dos testes deste modo: o sidecar é um JSON com os campos que a leitura devolve
    (`TagsList`, `HierarchicalSubject`), e cada lote lido fica anotado em `reads`."""

    def __init__(self) -> None:
        self.reads: list[list[str]] = []

    def executable(self) -> str:
        return "exiftool"

    def run(self, args: Sequence[str]) -> ExifToolOutput:
        assert args[0] == "-j", args
        files = [arg for arg in args if not arg.startswith("-")]
        self.reads.append(files)
        records: list[dict[str, Any]] = []
        for file in files:
            try:
                fields = json.loads(Path(file).read_text(encoding="utf-8"))
            except OSError:
                continue
            records.append({"SourceFile": file, **fields})
        return ExifToolOutput(json.dumps(records), "")

    def close(self) -> None:
        pass


def write_sidecar(media: Path, **fields: Any) -> Path:
    sidecar = Path(f"{media}.xmp")
    sidecar.write_text(json.dumps(fields), encoding="utf-8")
    return sidecar


def put_photo(folder: Path, name: str, taken: str | None = "2024:12:24 19:00:00") -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image_bytes(taken=taken))
    return path


def folders_config(root: Path, **extra: Any) -> AppConfig:
    inbox, library = root / "Entrada", root / "Biblioteca"
    inbox.mkdir(exist_ok=True)
    library.mkdir(exist_ok=True)
    return AppConfig(
        library=LibraryConfig(mode="folders"),
        paths=PathsConfig(inbox=str(inbox), library=str(library)),
        **extra,
    )


@pytest.fixture
def library(app_dirs: Path) -> Path:
    config = folders_config(app_dirs)
    save_config(config)
    return Path(config.paths.library)


@pytest.fixture
def tool() -> FakeExifTool:
    return FakeExifTool()


@pytest.fixture
def client(make_client, tool: FakeExifTool) -> TestClient:
    client = make_client()
    client.app.state.exiftool = tool  # type: ignore[attr-defined]
    return client


def state(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def tag_paths(client: TestClient) -> list[str]:
    response = client.get(TAGS)
    assert response.status_code == 200, response.text
    return [tag["path"] for tag in response.json()["tags"]]


# --- o modo --------------------------------------------------------------------------------------


def test_the_mode_is_digikam_unless_chosen(client: TestClient, app_dirs: Path) -> None:
    assert AppConfig().library.mode == "digikam"
    # Um config.toml de antes do modo continua no digiKam.
    save_config(AppConfig())
    text = (app_dirs / "appdata" / "mediatagger" / "config.toml").read_text(encoding="utf-8")
    (app_dirs / "appdata" / "mediatagger" / "config.toml").write_text(
        text.replace('[library]\nmode = "digikam"\n', ""), encoding="utf-8"
    )
    assert load_config().library.mode == "digikam"

    response = client.patch(
        "/api/config", json={"key": "library.mode", "value": "folders"}, headers=ORIGIN
    )
    assert response.status_code == 200, response.text
    assert load_config().library.mode == "folders"
    refused = client.patch(
        "/api/config", json={"key": "library.mode", "value": "outro"}, headers=ORIGIN
    )
    assert refused.status_code == 422


# --- o catálogo ----------------------------------------------------------------------------------


def test_the_catalog_comes_from_the_sidecars_of_the_library(
    client: TestClient, library: Path
) -> None:
    natal = put_photo(library, "2024/natal.jpg")
    write_sidecar(natal, TagsList=[NATAL])
    praia = put_photo(library, "2024/praia.jpg", taken="2024:01:10 09:00:00")
    write_sidecar(praia, HierarchicalSubject=["Lugar|Praia"])
    put_photo(library, "2024/sem_tag.jpg")
    (library / "notas.txt").write_text("nada", encoding="utf-8")

    catalog = library_source(load_config(), state(client), client.app.state.exiftool)  # type: ignore[attr-defined]

    by_name = {item.path.name: item for item in catalog.items}
    assert sorted(by_name) == ["natal.jpg", "praia.jpg"]
    assert by_name["natal.jpg"].tags == (NATAL,)
    assert by_name["natal.jpg"].taken_at == datetime(2024, 12, 24, 19, 0)
    assert by_name["praia.jpg"].tags == ("Lugar/Praia",)
    assert by_name["natal.jpg"].kind == "photo"
    assert [tag.path for tag in catalog.tags] == ["Evento", NATAL, "Lugar", "Lugar/Praia"]
    assert [tag.path for tag in catalog.suggestible_tags] == [NATAL, "Lugar/Praia"]
    assert [tag.path for tag in catalog.branch_tags] == ["Evento", "Lugar"]
    assert catalog.person_tags == ()
    assert [root.path for root in catalog.roots] == [library]
    usage = {tag.path: tag.usage for tag in catalog.tags}
    assert usage == {"Evento": 0, NATAL: 1, "Lugar": 0, "Lugar/Praia": 1}


def test_the_catalog_reads_again_only_what_changed_and_keeps_the_id(
    client: TestClient, library: Path, tool: FakeExifTool
) -> None:
    config = load_config()
    natal = put_photo(library, "natal.jpg")
    write_sidecar(natal, TagsList=[NATAL])
    praia = put_photo(library, "praia.jpg")
    write_sidecar(praia, TagsList=[PRAIA])

    first = {item.path.name: item.id for item in library_source(config, state(client), tool).items}
    library_source(config, state(client), tool)
    assert len(tool.reads) == 1

    # O sidecar mudou: só ele é lido de novo, e a mídia continua com o mesmo id.
    sidecar = write_sidecar(praia, TagsList=[PRAIA, SERRA])
    stat = sidecar.stat()
    os.utime(sidecar, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    natal.unlink()
    again = library_source(config, state(client), tool)

    assert tool.reads[-1] == [f"{os.path.normpath(praia)}.xmp"]
    assert [(item.path.name, item.id, item.tags) for item in again.items] == [
        ("praia.jpg", first["praia.jpg"], (PRAIA, SERRA))
    ]


def test_the_catalog_without_items_uses_the_cache(
    client: TestClient, library: Path, tool: FakeExifTool
) -> None:
    config = load_config()
    write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL])
    # Com a lista vazia, a leitura sem as mídias ainda lê as pastas: é ela que semeia a lista.
    first = library_source(config, state(client), tool, with_items=False)
    write_sidecar(put_photo(library, "praia.jpg"), TagsList=[PRAIA])
    second = library_source(config, state(client), tool, with_items=False)

    assert first.items == second.items == ()
    assert [tag.path for tag in second.tags] == ["Evento", NATAL]
    assert len(tool.reads) == 1


# --- a lista de tags -----------------------------------------------------------------------------


def test_the_tag_list_starts_with_the_sidecar_tags(client: TestClient, library: Path) -> None:
    write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL, PRAIA])

    response = client.get(TAGS)

    assert response.status_code == 200
    assert response.json()["tags"] == [
        {"path": "Evento", "has_children": True, "usage": 0, "suggestible": False},
        {"path": NATAL, "has_children": False, "usage": 1, "suggestible": True},
        {"path": "Lugar", "has_children": True, "usage": 0, "suggestible": False},
        {"path": PRAIA, "has_children": False, "usage": 1, "suggestible": True},
    ]


def test_creating_renaming_and_deleting_tags_changes_only_the_list(
    client: TestClient, library: Path
) -> None:
    sidecar = write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL])
    before = sidecar.read_bytes()

    created = client.post(TAGS, json={"path": " Lugar / Serra "}, headers=ORIGIN)
    assert created.status_code == 200, created.text
    assert tag_paths(client) == ["Evento", NATAL, "Lugar", SERRA]

    repeated = client.post(TAGS, json={"path": "evento/natal"}, headers=ORIGIN)
    assert repeated.status_code == 400
    assert "Evento/Natal" in repeated.json()["detail"]
    assert client.post(TAGS, json={"path": "Evento//"}, headers=ORIGIN).status_code == 400

    renamed = client.post(
        f"{TAGS}/rename", json={"path": "Evento", "new_path": "Festa"}, headers=ORIGIN
    )
    assert renamed.status_code == 200, renamed.text
    assert tag_paths(client) == ["Festa", "Festa/Natal", "Lugar", SERRA]
    clash = client.post(
        f"{TAGS}/rename", json={"path": "Festa", "new_path": "lugar"}, headers=ORIGIN
    )
    assert clash.status_code == 400

    deleted = client.post(f"{TAGS}/delete", json={"path": "Lugar"}, headers=ORIGIN)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["removed"] == 2
    assert tag_paths(client) == ["Festa", "Festa/Natal"]

    # O sidecar fica como estava; a lista que fica vazia volta a nascer dos sidecars.
    assert sidecar.read_bytes() == before
    client.post(f"{TAGS}/delete", json={"path": "Festa"}, headers=ORIGIN)
    assert tag_paths(client) == ["Evento", NATAL]


def test_a_renamed_tag_is_what_the_model_can_suggest(client: TestClient, library: Path) -> None:
    write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL])
    client.post(f"{TAGS}/rename", json={"path": NATAL, "new_path": "Evento/Ceia"}, headers=ORIGIN)

    tags = client.get("/api/library/tags").json()

    assert [tag["path"] for tag in tags] == ["Evento/Ceia"]


def test_the_tag_routes_refuse_the_digikam_mode(client: TestClient, app_dirs: Path) -> None:
    save_config(AppConfig())

    response = client.get(TAGS)

    assert response.status_code == 400
    assert "digiKam" in response.json()["detail"]


# --- a Revisão -----------------------------------------------------------------------------------


@pytest.fixture
def review(client: TestClient, app_dirs: Path) -> Review:
    inbox = Inbox(app_dirs)
    config = folders_config(app_dirs)
    config.paths.inbox = str(inbox.folder)
    save_config(config)
    return Review(client, inbox)


def test_an_approved_new_tag_enters_the_list(client: TestClient, review: Review) -> None:
    key, _ = new_group(review)

    review.approve({"group": key}, new_tag_name="Formatura")

    assert tag_paths(client) == ["Evento", "Evento/Formatura"]


def test_without_digikam_the_review_adds_and_removes_tags(
    client: TestClient, review: Review
) -> None:
    client.post(TAGS, json={"path": SERRA}, headers=ORIGIN)
    item = review.photo("a.jpg", tags=[PRAIA])
    review.approve(review.ids(item))

    added = review.act("tags", review.ids(item), mode="add", tags=[SERRA, "Evento/Ceia "])
    assert added["changed"] == 1
    removed = review.act("tags", review.ids(item), mode="remove", tags=[PRAIA])
    assert removed["changed"] == 1

    with review.database.session() as session:
        tags = session.query(PhotoReview).filter_by(item_id=item).one().tags
    assert tags == [SERRA, "Evento/Ceia"]
    # A tag que a aprovação trouxe também entrou na lista.
    assert tag_paths(client) == ["Evento", "Evento/Ceia", "Lugar", PRAIA, SERRA]

    invalid = review.post("/tags", {"target": review.ids(item), "mode": "add", "tags": ["A//B"]})
    assert invalid.status_code == 400


def test_with_digikam_the_review_only_replaces_tags(client: TestClient, app_dirs: Path) -> None:
    inbox = Inbox(app_dirs)
    inbox.save_config()
    review = Review(client, inbox)
    item = review.photo("a.jpg", tags=[PRAIA])

    response = review.post("/tags", {"target": review.ids(item), "mode": "add", "tags": [PRAIA]})

    assert response.status_code == 422


# --- Medir acerto --------------------------------------------------------------------------------


def test_measuring_without_labeled_photos_is_a_warning(client: TestClient, library: Path) -> None:
    put_photo(library, "sem_tag.jpg")

    body = client.get("/api/evaluation/readiness").json()

    assert body["ready"] is False
    assert body["message"].startswith("Ainda não há fotos rotuladas na Biblioteca para medir")
    write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL])
    assert client.get("/api/evaluation/readiness").json() == {"ready": True, "message": None}


def test_with_digikam_measuring_is_always_ready(client: TestClient, app_dirs: Path) -> None:
    Inbox(app_dirs).save_config()

    assert client.get("/api/evaluation/readiness").json() == {"ready": True, "message": None}


# --- as pastas do Aplicar ------------------------------------------------------------------------


def test_the_destination_has_the_event_folder_when_the_media_has_an_event_tag() -> None:
    library = os.path.normpath("/Biblioteca")

    with_event = destination_folder(library, 2024, [PRAIA, NATAL], "Evento")
    without_event = destination_folder(library, 2024, [PRAIA], "Evento")
    without_branch = destination_folder(library, 2024, [NATAL], None)

    assert with_event == os.path.join(library, "2024", "Natal")
    assert without_event == without_branch == os.path.join(library, "2024")


def test_the_event_folder_name_is_valid_on_windows() -> None:
    assert folder_name('Ceia: "Natal"?') == "Ceia_ _Natal__"
    assert folder_name("Viagem. ") == "Viagem"
    assert folder_name("CON") == "CON_"
    assert folder_name("nul.txt") == "nul.txt_"
    assert event_folder(["Evento/..."], "Evento") is None
    assert event_folder(["Evento/A|B"], "Evento") == "A_B"


def test_the_apply_preview_counts_the_event_folders(
    client: TestClient, review: Review, app_dirs: Path
) -> None:
    config = load_config()
    config.classification = ClassificationConfig(events_branch="Evento")
    save_config(config)
    client.post(TAGS, json={"path": NATAL}, headers=ORIGIN)
    taken = datetime(2024, 12, 24, 19, 0)
    with_event = review.photo("natal.jpg", tags=[NATAL], taken_at=taken)
    plain = review.photo("praia.jpg", tags=[PRAIA], taken_at=taken)
    review.approve(review.ids(with_event, plain))

    response = client.post("/api/apply/preview", headers=ORIGIN)

    assert response.status_code == 200, response.text
    folders = response.json()["library"]["folders"]
    assert folders == [
        {"folder": "2024", "media_count": 1},
        {"folder": os.path.join("2024", "Natal"), "media_count": 1},
    ]
    assert client.get("/api/apply/check").status_code == 400


# --- duplicatas contra a Biblioteca --------------------------------------------------------------


def test_the_inbox_is_compared_with_the_library_without_the_database(
    client: TestClient, library: Path
) -> None:
    content = image_bytes((120, 90))
    put = library / "2024" / "original.jpg"
    put.parent.mkdir()
    put.write_bytes(content)
    (Path(load_config().paths.inbox) / "copia.jpg").write_bytes(content)

    response = client.post("/api/inventory/run", headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]

    summary = client.get("/api/inventory/summary").json()["duplicates"]
    assert summary["library_compared"] is True
    assert summary["exact_in_library"] == 1


def test_the_hd_is_compared_with_the_library_without_the_database(
    client: TestClient, app_dirs: Path
) -> None:
    hd = app_dirs / "HD"
    hd.mkdir()
    config = folders_config(app_dirs, hd=HdConfig(source=str(hd)))
    save_config(config)
    (Path(config.paths.library) / "natal.jpg").write_bytes(image_bytes())
    (hd / "copia_do_natal.jpg").write_bytes(image_bytes())
    (hd / "nova.jpg").write_bytes(image_bytes((80, 60)))

    response = client.post("/api/hd/run", headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]

    summary = client.get("/api/hd/summary").json()
    assert summary["library_compared"] is True
    assert summary["media"]["in_library"] == 1


def test_a_missing_library_fails_the_round_instead_of_looking_empty(
    client: TestClient, app_dirs: Path
) -> None:
    config = folders_config(app_dirs)
    shutil.rmtree(config.paths.library)
    save_config(config)

    response = client.post("/api/inventory/run", headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]

    overview = client.get("/api/jobs").json()
    assert "A Biblioteca não foi encontrada" in json.dumps(overview, ensure_ascii=False)


# --- assistente e Diagnóstico --------------------------------------------------------------------


def test_the_setup_does_not_ask_for_the_database(client: TestClient, library: Path) -> None:
    body = client.get("/api/setup").json()

    assert body["needed"] is False
    assert body["steps"]["database"] == {"ok": True, "message": None}
    assert body["collection_roots"] == []
    assert body["sidecar"]["status"] == "ok"


def test_the_diagnostics_leave_out_the_digikam_checks(client: TestClient, library: Path) -> None:
    checks = {check["id"]: check for check in client.get("/api/diagnostics/quick").json()["checks"]}

    assert "database" not in checks
    assert "digikamrc" not in checks
    assert checks["config"]["status"] == "ok", checks["config"]


# --- com o exiftool de verdade -------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("exiftool") is None, reason="sem exiftool")
def test_the_catalog_reads_sidecars_written_by_the_app(
    exiftool: ExifTool, app_dirs: Path, library: Path
) -> None:
    media = put_photo(library, "natal.jpg")
    sidecar = f"{media}.xmp"
    create_sidecar(exiftool, str(media), sidecar)
    append_tags(exiftool, sidecar, [NATAL])
    database = StateDatabase()
    database.open()
    try:
        catalog = read_folder_library(database, exiftool, str(library))
    finally:
        database.close()

    assert [item.tags for item in catalog.items] == [(NATAL,)]
    assert [tag.path for tag in catalog.suggestible_tags] == [NATAL]


def test_a_missing_library_keeps_the_catalog_cache(
    client: TestClient, library: Path, tool: FakeExifTool
) -> None:
    write_sidecar(put_photo(library, "natal.jpg"), TagsList=[NATAL])
    assert client.get(TAGS).status_code == 200
    moved = library.with_name("Desconectada")
    library.rename(moved)

    response = client.get("/api/classification/events-branch")

    assert response.status_code == 400
    assert "A Biblioteca não foi encontrada" in response.json()["detail"]
    moved.rename(library)
    reads = len(tool.reads)
    assert [
        item.path.name for item in library_source(load_config(), state(client), tool).items
    ] == ["natal.jpg"]
    assert len(tool.reads) == reads
