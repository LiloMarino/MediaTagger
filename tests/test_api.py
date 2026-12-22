from pathlib import Path

import httpx
import pytest

from backend import config
from backend.config import (
    AppConfig,
    ClassificationConfig,
    DigikamConfig,
    DuplicatesConfig,
    ModelConfig,
    PathsConfig,
)
from backend.digikam import db
from helpers import ORIGIN, add_root, create_digikam_db, digikam_connection, write_digikamrc


def test_get_config_first_time_prefills_the_database_from_digikamrc(client, app_dirs: Path) -> None:
    write_digikamrc(app_dirs / "localappdata", db_folder="C:/Fotos/Banco/")

    body = client.get("/api/config").json()

    assert body["saved"] is False
    assert body["config"]["digikam"]["database"] == "C:/Fotos/Banco/digikam4.db"
    assert body["config"]["model"]["base_url"] == "http://localhost:1234/v1"
    assert body["config"]["model"]["max_side"] == 1024
    assert body["config"]["model"]["timeout_seconds"] == 300
    assert body["config"]["duplicates"]["phash_limit"] == config.DEFAULT_PHASH_LIMIT
    assert not config.config_exists()


def test_get_config_first_time_without_digikamrc_has_an_empty_database(client) -> None:
    body = client.get("/api/config").json()
    assert body["saved"] is False
    assert body["config"]["digikam"]["database"] == ""


def patch(client, key: str, value) -> httpx.Response:
    return client.patch("/api/config", json={"key": key, "value": value}, headers=ORIGIN)


def test_patch_config_saves_only_the_changed_key_and_keeps_the_others(client) -> None:
    config.save_config(
        AppConfig(
            digikam=DigikamConfig(database="C:/Fotos/Banco/digikam4.db"),
            paths=PathsConfig(inbox="C:/Fotos/Entrada", library="C:/Fotos/Biblioteca"),
            model=ModelConfig(name="um-modelo"),
            classification=ClassificationConfig(
                max_items=50, stop_at="06:00", events_branch="Evento"
            ),
        )
    )
    before = config.load_config()

    response = patch(client, "duplicates.phash_limit", 12)

    assert response.status_code == 200
    assert response.json()["config"]["duplicates"]["phash_limit"] == 12
    after = config.load_config()
    assert after == before.model_copy(update={"duplicates": DuplicatesConfig(phash_limit=12)})
    assert client.get("/api/config").json()["config"] == after.model_dump()


@pytest.mark.parametrize("value", [75, 99, 100])
def test_patch_config_accepts_the_maximum_similarity_from_75_to_100(client, value: int) -> None:
    config.save_config(AppConfig())

    response = patch(client, "duplicates.max_similarity", value)

    assert response.status_code == 200
    assert config.load_config().duplicates.max_similarity == value


def test_the_maximum_similarity_defaults_to_100(client) -> None:
    config.save_config(AppConfig())

    assert client.get("/api/config").json()["config"]["duplicates"]["max_similarity"] == 100


def test_the_minimum_side_of_the_cleanup_defaults_to_800_and_the_patch_accepts_it(client) -> None:
    config.save_config(AppConfig())
    assert client.get("/api/config").json()["config"]["cleanup"]["min_side"] == 800

    response = patch(client, "cleanup.min_side", 1200)

    assert response.status_code == 200
    assert response.json()["config"]["cleanup"]["min_side"] == 1200
    assert config.load_config().cleanup.min_side == 1200


def test_patch_config_accepts_a_null_for_an_optional_limit(client) -> None:
    config.save_config(AppConfig(classification=ClassificationConfig(max_items=50)))

    assert patch(client, "classification.max_items", None).status_code == 200

    assert config.load_config().classification.max_items is None


def test_patch_config_the_first_time_saves_the_database_from_digikamrc(
    client, app_dirs: Path
) -> None:
    write_digikamrc(app_dirs / "localappdata", db_folder="C:/Fotos/Banco/")

    body = patch(client, "model.name", "um-modelo").json()

    assert body["saved"] is True
    saved = config.load_config()
    assert saved.model.name == "um-modelo"
    assert saved.digikam.database == "C:/Fotos/Banco/digikam4.db"


def test_patch_config_keeps_the_library_options_in_the_answer(client, app_dirs: Path) -> None:
    first_time_config(
        client,
        app_dirs,
        ("volumeid:?path=D:/", "/Fotos"),
        ("volumeid:?path=E:/", "/Videos"),
    )

    body = patch(client, "duplicates.phash_limit", 6).json()

    assert body["library_options"] == [str(Path("D:/Fotos")), str(Path("E:/Videos"))]


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("duplicates.phash_limit", -1, "O valor mínimo é 0."),
        ("duplicates.phash_limit", None, "Informe um número."),
        ("duplicates.phash_limit", 1.5, "Informe um número inteiro."),
        ("duplicates.max_similarity", 74, "O valor mínimo é 75."),
        ("duplicates.max_similarity", 101, "O valor máximo é 100."),
        ("cleanup.min_side", 0, "O valor mínimo é 1."),
        ("model.max_side", 10, "O valor mínimo é 64."),
        ("classification.stop_at", "25:00", "Informe o horário no formato HH:MM."),
    ],
)
def test_patch_config_refuses_an_invalid_value_with_the_message_and_the_field(
    client, key: str, value: object, message: str
) -> None:
    saved = AppConfig(duplicates=DuplicatesConfig(phash_limit=8))
    config.save_config(saved)
    text_before = config.config_path().read_text(encoding="utf-8")

    response = patch(client, key, value)

    assert response.status_code == 422
    assert response.json() == {"detail": message, "field": key}
    assert config.config_path().read_text(encoding="utf-8") == text_before


def test_patch_config_saves_a_phash_limit_above_16_as_16(client) -> None:
    response = patch(client, "duplicates.phash_limit", 17)

    assert response.status_code == 200
    assert response.json()["config"]["duplicates"]["phash_limit"] == 16
    assert config.load_config().duplicates.phash_limit == 16


def test_patch_config_refused_the_first_time_creates_no_file(client) -> None:
    assert patch(client, "duplicates.phash_limit", -1).status_code == 422
    assert not config.config_exists()


@pytest.mark.parametrize("key", ["duplicates", "duplicates.nope", "nope.phash_limit", ""])
def test_patch_config_refuses_an_unknown_key(client, key: str) -> None:
    config.save_config(AppConfig())
    text_before = config.config_path().read_text(encoding="utf-8")

    response = patch(client, key, 1)

    assert response.status_code == 422
    assert response.json()["field"] == key
    assert config.config_path().read_text(encoding="utf-8") == text_before


def test_patch_config_needs_the_origin_header(client) -> None:
    response = client.patch("/api/config", json={"key": "model.name", "value": "x"})

    assert response.status_code == 403


def test_get_config_with_an_unreadable_file_behaves_like_the_first_time(client) -> None:
    path = config.config_path()
    path.parent.mkdir(parents=True)
    path.write_text("[", encoding="utf-8")
    assert client.get("/api/config").json()["saved"] is False


def digikam_with_roots(folder: Path, *identifiers_and_paths: tuple[str, str]) -> Path:
    folder.mkdir()
    database = create_digikam_db(folder / "digikam4.db")
    with digikam_connection(database) as connection:
        for root_id, (identifier, path) in enumerate(identifiers_and_paths, start=1):
            add_root(connection, root_id, identifier, path)
    return database


def first_time_config(client, app_dirs: Path, *roots: tuple[str, str]) -> dict:
    folder = app_dirs / "banco"
    digikam_with_roots(folder, *roots)
    write_digikamrc(app_dirs / "localappdata", db_folder=f"{folder.as_posix()}/")
    return client.get("/api/config").json()


def test_get_config_suggests_the_only_collection_root_as_the_library(client, app_dirs) -> None:
    body = first_time_config(client, app_dirs, ("volumeid:?path=D:/", "/Fotos/Biblioteca"))

    expected = str(Path("D:/Fotos/Biblioteca"))
    assert body["config"]["paths"]["library"] == expected
    assert body["library_options"] == [expected]


def test_get_config_resolves_the_root_by_the_volume_serial(client, app_dirs, monkeypatch) -> None:
    monkeypatch.setattr(db, "list_drive_serials", lambda: {"1a2b3c4d": "E:"})

    body = first_time_config(client, app_dirs, ("volumeid:?uuid=1a2b3c4d", "/Fotos"))

    assert body["config"]["paths"]["library"] == str(Path("E:/Fotos"))


def test_get_config_offers_every_root_when_there_is_more_than_one(client, app_dirs) -> None:
    body = first_time_config(
        client,
        app_dirs,
        ("volumeid:?path=D:/", "/Fotos"),
        ("volumeid:?path=E:/", "/Videos"),
        ("volumeid:?uuid=ffffffff", "/Ausente"),
    )

    assert body["config"]["paths"]["library"] == ""
    assert body["library_options"] == [str(Path("D:/Fotos")), str(Path("E:/Videos"))]


def test_get_config_has_no_options_without_a_collection_root(client, app_dirs) -> None:
    assert first_time_config(client, app_dirs)["library_options"] == []


def test_get_config_has_no_options_when_the_database_is_missing(client, app_dirs) -> None:
    write_digikamrc(app_dirs / "localappdata", db_folder=f"{(app_dirs / 'nada').as_posix()}/")
    assert client.get("/api/config").json()["library_options"] == []


def test_get_config_keeps_a_library_that_is_already_set(client, app_dirs) -> None:
    database = digikam_with_roots(app_dirs / "banco", ("volumeid:?path=D:/", "/Fotos"))
    config.save_config(
        config.AppConfig(
            digikam=config.DigikamConfig(database=str(database)),
            paths=config.PathsConfig(library="C:/Minha/Biblioteca"),
        )
    )

    body = client.get("/api/config").json()

    assert body["saved"] is True
    assert body["config"]["paths"]["library"] == "C:/Minha/Biblioteca"
    assert body["library_options"] == []


def test_get_config_suggests_the_library_when_the_saved_one_is_empty(client, app_dirs) -> None:
    database = digikam_with_roots(app_dirs / "banco", ("volumeid:?path=D:/", "/Fotos"))
    config.save_config(config.AppConfig(digikam=config.DigikamConfig(database=str(database))))

    body = client.get("/api/config").json()

    assert body["saved"] is True
    assert body["config"]["paths"]["library"] == str(Path("D:/Fotos"))


def test_models_route_asks_the_backend_to_call_the_server(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://modelo.test/v1/models"
        return httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]})

    body = (
        make_client(handler).get("/api/models", params={"base_url": "http://modelo.test/v1"}).json()
    )
    assert body == {"models": ["a", "b"], "error": None}


def test_models_route_says_when_the_server_does_not_answer(make_client) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusado", request=request)

    body = (
        make_client(refuse).get("/api/models", params={"base_url": "http://modelo.test/v1"}).json()
    )
    assert body["models"] == []
    assert body["error"]


def test_diagnostics_route(make_client) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": "um-modelo"}]})

    body = make_client(handler).get("/api/diagnostics").json()
    assert body["has_errors"] is True
    assert {check["id"] for check in body["checks"]} >= {"config", "database", "digikamrc"}
    assert {check["status"] for check in body["checks"]} <= {"ok", "warning", "error"}


def test_quick_diagnostics_skips_the_image_probe(make_client) -> None:
    posts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            posts.append(request)
            return httpx.Response(
                200, json={"choices": [{"message": {"content": '{"color": "red"}'}}]}
            )
        return httpx.Response(200, json={"data": [{"id": "um-modelo"}]})

    config.save_config(config.AppConfig(model=config.ModelConfig(name="um-modelo")))
    client = make_client(handler)
    quick = client.get("/api/diagnostics/quick").json()
    assert posts == []
    assert "model_response" not in {check["id"] for check in quick["checks"]}
    assert "model_server" in {check["id"] for check in quick["checks"]}

    full = client.get("/api/diagnostics").json()
    assert "model_response" in {check["id"] for check in full["checks"]}
    assert len(posts) == 1


def test_openapi_has_stable_operation_ids_and_schema_names(client) -> None:
    document = client.get("/openapi.json").json()
    operation_ids = {
        operation["operationId"]
        for path in document["paths"].values()
        for operation in path.values()
    }
    assert operation_ids == {
        "get_health",
        "get_config",
        "patch_config",
        "get_flow",
        "get_setup",
        "get_inbox_counts",
        "get_models",
        "get_model_in_use",
        "get_diagnostics",
        "get_quick_diagnostics",
        "get_current_job",
        "get_jobs_overview",
        "remove_queued_job",
        "stop_job",
        "browse_path",
        "classify_test_photo",
        "start_evaluation_run",
        "list_evaluation_runs",
        "get_grouping_cutoffs",
        "get_evaluation_report",
        "resume_evaluation_run",
        "get_evaluation_readiness",
        "get_discovery_overview",
        "export_discovery_groups",
        "start_discovery_run",
        "list_discovery_runs",
        "get_discovery_report",
        "start_inventory",
        "get_inventory_summary",
        "list_inventory_failures",
        "get_inventory_thumbnail",
        "get_inventory_preview",
        "start_hd_inventory",
        "get_hd_summary",
        "list_hd_failures",
        "start_classification",
        "get_classification_summary",
        "list_classification_failures",
        "get_events_branch",
        "list_library_tags",
        "list_app_tags",
        "create_app_tag",
        "rename_app_tag",
        "delete_app_tag",
        "preview_move_duplicates",
        "move_duplicates",
        "get_cleanup_summary",
        "get_cleanup_days",
        "get_cleanup_decisions",
        "post_cleanup_decision",
        "remark_cleanup",
        "calculate_cleanup_signals",
        "preview_discard",
        "discard_marked",
        "get_cleanup_zoom",
        "get_cleanup_video",
        "search_duplicates",
        "get_duplicate_groups",
        "set_group_reference",
        "keep_duplicates",
        "restore_duplicates",
        "get_kept_duplicates",
        "get_library_thumbnail",
        "get_library_preview",
        "preview_apply",
        "apply_review",
        "check_apply",
        "list_runs",
        "get_run_report",
        "preview_undo",
        "undo_run",
        "get_trash",
        "get_trash_thumbnail",
        "get_trash_zoom",
        "get_trash_video",
        "preview_restore",
        "restore",
        "preview_empty",
        "empty_trash",
        "get_review_summary",
        "list_review_groups",
        "list_review_photos",
        "decide_group",
        "leave_untagged",
        "revert_photos",
        "change_photo_tags",
        "restore_photo_tags",
        "list_suggested_tags",
        "decide_suggested_tag",
    }
    names = set(document["components"]["schemas"])
    assert {"AppConfig", "ConfigResponse", "ModelsResponse", "DiagnosticsReport"} <= names
    assert not any(name.endswith(("-Input", "-Output")) for name in names)


# --- frontend -------------------------------------------------------------------------------


def make_static(root: Path) -> Path:
    static = root / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return static


def test_serves_assets_and_falls_back_to_index_for_spa_paths(make_client, tmp_path: Path) -> None:
    client = make_client(static_dir=make_static(tmp_path))

    assert client.get("/").text == "<html>app</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/diagnostics").text == "<html>app</html>"


def test_unknown_api_path_is_404_not_the_index(make_client, tmp_path: Path) -> None:
    client = make_client(static_dir=make_static(tmp_path))
    assert client.get("/api/nao-existe").status_code == 404
    assert client.get("/api").status_code == 404


def test_paths_outside_the_static_folder_are_not_served(make_client, tmp_path: Path) -> None:
    static = make_static(tmp_path)
    (tmp_path / "segredo.txt").write_text("segredo", encoding="utf-8")
    response = make_client(static_dir=static).get("/..%2Fsegredo.txt")
    assert "segredo" not in response.text


def test_without_the_build_the_root_explains_how_to_generate_it(
    make_client, tmp_path: Path
) -> None:
    response = make_client(static_dir=tmp_path / "vazio").get("/")
    assert response.status_code == 200
    assert "pnpm build:frontend" in response.text


def test_the_larger_model_fields_are_saved_through_the_config_route(client) -> None:
    assert patch(client, "classification.heavy_model", "modelo-grande").status_code == 200
    assert patch(client, "classification.heavy_timeout_seconds", 600).status_code == 200

    body = client.get("/api/config").json()["config"]["classification"]
    assert (body["heavy_model"], body["heavy_timeout_seconds"]) == ("modelo-grande", 600)
    assert patch(client, "classification.heavy_timeout_seconds", 0).status_code == 422
