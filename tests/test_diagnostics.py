import json
import sqlite3
from pathlib import Path

import httpx
import pytest

from backend import tools
from backend.config import AppConfig, DigikamConfig, ModelConfig, PathsConfig, save_config
from backend.diagnostics import (
    check_config,
    check_database,
    check_digikamrc,
    check_executable,
    check_model_response,
    check_model_server,
    run_diagnostics,
)
from helpers import (
    add_root,
    add_tag,
    create_digikam_db,
    digikam_connection,
    fake_model_server,
    lm_studio_model,
    write_digikamrc,
)


def complete_config(root: Path, model_name: str = "um-modelo") -> AppConfig:
    inbox = root / "Entrada"
    library = root / "Biblioteca"
    inbox.mkdir(exist_ok=True)
    library.mkdir(exist_ok=True)
    database = create_digikam_db(root / "digikam4.db")
    return AppConfig(
        digikam=DigikamConfig(database=str(database)),
        paths=PathsConfig(inbox=str(inbox), library=str(library)),
        model=ModelConfig(base_url="http://modelo.test/v1", name=model_name),
    )


def models_handler(*ids: str):
    return fake_model_server(listed=ids)


def completion(content: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


# --- configuração ---------------------------------------------------------------------------


def test_config_ok_when_complete_and_paths_exist(tmp_path: Path) -> None:
    config = complete_config(tmp_path)
    save_config(config)
    assert check_config(config, None).status == "ok"


def test_config_error_without_config_toml() -> None:
    check = check_config(AppConfig(), None)
    assert check.status == "error"
    assert check.action


def test_config_error_when_a_field_is_missing(tmp_path: Path) -> None:
    config = complete_config(tmp_path)
    config.paths.library = ""
    save_config(config)
    check = check_config(config, None)
    assert check.status == "error"
    assert "a Biblioteca" in check.message


def test_config_is_complete_without_a_pinned_model(tmp_path: Path) -> None:
    config = complete_config(tmp_path, model_name="")
    save_config(config)
    assert check_config(config, None).status == "ok"


def test_config_error_when_a_path_does_not_exist(tmp_path: Path) -> None:
    config = complete_config(tmp_path)
    config.paths.inbox = str(tmp_path / "Inexistente")
    save_config(config)
    check = check_config(config, None)
    assert check.status == "error"
    assert "Inexistente" in check.message


def test_config_error_when_config_toml_is_invalid() -> None:
    assert check_config(AppConfig(), "O config.toml é inválido").status == "error"


# --- servidor do modelo ---------------------------------------------------------------------


def test_model_server_ok() -> None:
    transport = httpx.MockTransport(models_handler("um-modelo", "outro"))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    assert check_model_server(config, transport).status == "ok"


def test_model_server_warning_when_the_chosen_model_is_not_listed() -> None:
    transport = httpx.MockTransport(models_handler("outro"))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    check = check_model_server(config, transport)
    assert check.status == "warning"
    assert check.action


def test_model_server_shows_the_pinned_model_and_where_it_comes_from() -> None:
    transport = httpx.MockTransport(models_handler("um-modelo"))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    check = check_model_server(config, transport)
    assert "um-modelo (fixado na configuração)" in check.message


def test_model_server_shows_the_loaded_model_and_where_it_comes_from() -> None:
    handler = fake_model_server(
        listed=["a", "b"],
        lm_studio=[lm_studio_model("a", "not-loaded"), lm_studio_model("b", "loaded")],
    )
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name=""))
    check = check_model_server(config, httpx.MockTransport(handler))
    assert check.status == "ok"
    assert "b (carregado no servidor)" in check.message


def test_model_server_error_when_no_model_is_loaded() -> None:
    handler = fake_model_server(listed=["a"], lm_studio=[lm_studio_model("a", "not-loaded")])
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name=""))
    check = check_model_server(config, httpx.MockTransport(handler))
    assert check.status == "error"
    assert "Carregue um modelo" in check.message
    assert check.action


def test_model_server_error_when_it_does_not_answer() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusado", request=request)

    check = check_model_server(AppConfig(), httpx.MockTransport(refuse))
    assert check.status == "error"
    assert check.action


def test_model_server_error_on_http_failure() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    assert check_model_server(AppConfig(), transport).status == "error"


# --- modelo recebe imagem e responde no esquema ---------------------------------------------


def test_model_response_ok_and_the_request_carries_image_and_schema() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return completion('{"color": "red"}')

    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    assert check_model_response(config, httpx.MockTransport(handler)).status == "ok"

    body = seen[0]
    assert body["model"] == "um-modelo"
    parts = body["messages"][0]["content"]
    image_url = next(part for part in parts if part["type"] == "image_url")["image_url"]["url"]
    assert image_url.startswith("data:image/jpeg;base64,")
    response_format = body["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["schema"]["properties"]["color"]["enum"]


def test_model_response_passes_a_wrong_color_that_obeys_the_schema() -> None:
    transport = httpx.MockTransport(lambda request: completion('{"color": "blue"}'))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    assert check_model_response(config, transport).status == "ok"


@pytest.mark.parametrize(
    "content",
    ["não é json", '{"color": "roxo"}', '{"cor": "red"}', '["red"]', '{"color": "red", "x": 1}'],
)
def test_model_response_error_when_the_answer_breaks_the_schema(content: str) -> None:
    transport = httpx.MockTransport(lambda request: completion(content))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    check = check_model_response(config, transport)
    assert check.status == "error"
    assert check.action


def test_model_response_error_when_the_server_rejects_the_request() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(400, json={"error": "sem imagem"})
    )
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    assert check_model_response(config, transport).status == "error"


def test_model_response_asks_the_loaded_model_when_none_is_pinned() -> None:
    seen: list[dict] = []

    def chat(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return completion('{"color": "red"}')

    handler = fake_model_server(lm_studio=[lm_studio_model("carregado", "loaded")], chat=chat)
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name=""))
    assert check_model_response(config, httpx.MockTransport(handler)).status == "ok"
    assert seen[0]["model"] == "carregado"


def test_model_response_error_without_any_model_on_the_server() -> None:
    handler = fake_model_server(chat=lambda request: completion("{}"))
    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name=""))
    check = check_model_response(config, httpx.MockTransport(handler))
    assert check.status == "error"
    assert "Carregue um modelo" in check.message


def test_model_response_waits_up_to_120_seconds() -> None:
    timeouts: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"]["read"])
        return completion('{"color": "red"}')

    config = AppConfig(model=ModelConfig(base_url="http://modelo.test/v1", name="um-modelo"))
    check_model_response(config, httpx.MockTransport(handler))
    assert timeouts == [120.0]


# --- exiftool e ffmpeg ----------------------------------------------------------------------


def test_executable_ok_and_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"C:/Ferramentas/{name}.exe")
    assert check_executable("exiftool", "ExifTool", "instale").status == "ok"

    monkeypatch.setattr(tools.shutil, "which", lambda name: None)
    check = check_executable("ffmpeg", "FFmpeg", "instale o ffmpeg")
    assert check.status == "error"
    assert check.message == "O ffmpeg não foi encontrado; procurei no PATH."
    assert check.action == "instale o ffmpeg"


# --- banco do digiKam -----------------------------------------------------------------------


def database_config(database: Path) -> AppConfig:
    return AppConfig(digikam=DigikamConfig(database=str(database)))


def test_database_ok_reads_the_snapshot_and_counts_the_suggestible_tags(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")
        add_tag(connection, 2, 1, "Natal")
        add_tag(connection, 3, 0, "Pessoas")
        add_tag(connection, 4, 3, "Ana", "person")
        add_root(connection, 1, "volumeid:?uuid=1a2b3c4d", "/Fotos/Biblioteca")

    check = check_database(database_config(database), lambda: {"1a2b3c4d": "C:"})

    assert check.status == "ok"
    assert "2 tags que o modelo pode sugerir" in check.message
    assert "16" in check.message


def test_database_ok_with_a_single_suggestible_tag(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")
    check = check_database(database_config(database))
    assert "1 tag que o modelo pode sugerir" in check.message


def test_database_warns_when_the_schema_version_is_not_the_tested_one(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db", version="13")
    check = check_database(database_config(database))
    assert check.status == "warning"
    assert "13" in check.message
    assert "16" in check.message
    assert check.action


def test_database_warns_about_an_unresolved_root_with_the_path_the_database_keeps(
    tmp_path: Path,
) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_root(connection, 1, "volumeid:?uuid=ffffffff", "/Fotos/Biblioteca")

    check = check_database(database_config(database), lambda: {})

    assert check.status == "warning"
    assert "/Fotos/Biblioteca" in check.message


def test_database_opens_read_only_in_wal_mode_without_wal_and_shm_files(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "wal.db", wal=True)
    for leftover in tmp_path.glob("wal.db-*"):
        leftover.unlink()
    assert check_database(database_config(database)).status == "ok"


def test_database_never_writes_to_the_file(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    before = database.read_bytes()
    check_database(database_config(database))
    assert database.read_bytes() == before


def test_database_error_when_the_file_is_missing(tmp_path: Path) -> None:
    config = AppConfig(digikam=DigikamConfig(database=str(tmp_path / "nao-existe.db")))
    assert check_database(config).status == "error"
    assert check_database(AppConfig()).status == "error"


def test_database_error_without_dbversion(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db", version=None)
    check = check_database(AppConfig(digikam=DigikamConfig(database=str(database))))
    assert check.status == "error"
    assert "DBVersion" in check.message


def test_database_error_without_settings_table_or_when_not_sqlite(tmp_path: Path) -> None:
    empty = tmp_path / "vazio.db"
    sqlite3.connect(empty).close()
    assert check_database(AppConfig(digikam=DigikamConfig(database=str(empty)))).status == "error"

    text = tmp_path / "texto.db"
    text.write_text("isto não é um banco SQLite" * 20, encoding="utf-8")
    assert check_database(AppConfig(digikam=DigikamConfig(database=str(text)))).status == "error"


# --- digikamrc ------------------------------------------------------------------------------


def test_digikamrc_ok(app_dirs: Path) -> None:
    write_digikamrc(app_dirs / "localappdata")
    assert check_digikamrc().status == "ok"


def test_digikamrc_error_when_the_file_is_missing() -> None:
    assert check_digikamrc().status == "error"


@pytest.mark.parametrize(
    "overrides",
    [
        {"xmp_reading": "false"},
        {"xmp_reading": None},
        {"compatible_name": "true"},
        {"compatible_name": None},
        {"db_type": "QMYSQL"},
    ],
)
def test_digikamrc_error_on_required_keys_and_unsupported_database(
    app_dirs: Path, overrides: dict
) -> None:
    write_digikamrc(app_dirs / "localappdata", **overrides)
    check = check_digikamrc()
    assert check.status == "error"
    assert check.action


def test_digikamrc_says_when_the_database_is_not_sqlite(app_dirs: Path) -> None:
    write_digikamrc(app_dirs / "localappdata", db_type="QMYSQL")
    assert "QMYSQL" in check_digikamrc().message


@pytest.mark.parametrize("mode", ["0", "2", None])
def test_digikamrc_warning_when_writing_mode_is_not_sidecar_only(
    app_dirs: Path, mode: str | None
) -> None:
    write_digikamrc(app_dirs / "localappdata", writing_mode=mode)
    assert check_digikamrc().status == "warning"


def test_digikamrc_error_wins_over_the_warning(app_dirs: Path) -> None:
    write_digikamrc(app_dirs / "localappdata", xmp_reading="false", writing_mode="0")
    assert check_digikamrc().status == "error"


# --- relatório ------------------------------------------------------------------------------


def test_report_collects_every_check_and_flags_errors(tmp_path: Path) -> None:
    report = run_diagnostics(httpx.MockTransport(models_handler()))
    assert [check.id for check in report.checks] == [
        "config",
        "model_server",
        "model_response",
        "exiftool",
        "ffmpeg",
        "database",
        "digikamrc",
    ]
    assert report.has_errors
