from pathlib import Path

import httpx
import pytest
from PIL import Image

from backend import config as config_store
from backend import tools
from backend.config import AppConfig, DigikamConfig, PathsConfig, save_config
from helpers import ORIGIN, add_root, create_digikam_db, digikam_connection, write_digikamrc


def ready_config(root: Path) -> AppConfig:
    """Banco, entrada e Biblioteca existentes: o que o assistente exige."""
    inbox, library = root / "Entrada", root / "Biblioteca"
    inbox.mkdir()
    library.mkdir()
    database = create_digikam_db(root / "digikam4.db")
    return AppConfig(
        digikam=DigikamConfig(database=str(database)),
        paths=PathsConfig(inbox=str(inbox), library=str(library)),
    )


def digikam_rc_with_root(app_dirs: Path, library: Path) -> None:
    """O digikamrc aponta para um banco cuja única raiz da coleção é `library`."""
    folder = app_dirs / "banco"
    folder.mkdir()
    database = create_digikam_db(folder / "digikam4.db")
    with digikam_connection(database) as connection:
        relative = library.relative_to(library.anchor).as_posix()
        add_root(connection, 1, f"volumeid:?path={library.anchor}", f"/{relative}")
    write_digikamrc(app_dirs / "localappdata", db_folder=f"{folder.as_posix()}/")


def test_setup_is_needed_without_config_toml(client) -> None:
    body = client.get("/api/setup").json()
    assert body["needed"] is True
    assert body["steps"]["database"] == {
        "ok": False,
        "message": "Falta preencher o banco do digiKam.",
    }


def test_setup_is_needed_when_the_database_is_missing(client, app_dirs: Path) -> None:
    config = ready_config(app_dirs)
    config.digikam.database = ""
    save_config(config)

    body = client.get("/api/setup").json()

    assert body["needed"] is True
    assert body["steps"]["database"]["ok"] is False
    assert body["steps"]["inbox"] == {"ok": True, "message": None}
    assert body["steps"]["library"] == {"ok": True, "message": None}


def test_setup_is_needed_when_a_folder_is_not_on_disk(client, app_dirs: Path) -> None:
    config = ready_config(app_dirs)
    config.paths.inbox = str(app_dirs / "Inexistente")
    save_config(config)

    body = client.get("/api/setup").json()

    assert body["needed"] is True
    assert body["steps"]["inbox"]["ok"] is False
    assert "Inexistente" in body["steps"]["inbox"]["message"]
    assert body["steps"]["database"]["ok"] is True


def test_setup_is_not_needed_with_the_model_server_down(make_client, app_dirs: Path) -> None:
    save_config(ready_config(app_dirs))
    requests: list[httpx.Request] = []

    def server_down(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ConnectError("sem resposta", request=request)

    body = make_client(server_down).get("/api/setup").json()

    assert body["needed"] is False
    assert requests == []


def test_setup_is_needed_when_config_toml_cannot_be_read(client) -> None:
    path = config_store.config_path()
    path.parent.mkdir(parents=True)
    path.write_text("[", encoding="utf-8")
    assert client.get("/api/setup").json()["needed"] is True


def test_setup_first_time_shows_the_detected_database_and_the_only_root(
    client, app_dirs: Path
) -> None:
    library = app_dirs / "Biblioteca"
    library.mkdir()
    digikam_rc_with_root(app_dirs, library)

    body = client.get("/api/setup").json()

    assert body["needed"] is True
    assert body["steps"]["database"]["ok"] is True
    assert body["steps"]["library"]["ok"] is True
    assert body["collection_roots"] == [str(library)]


def test_setup_needs_the_library_saved_even_when_the_root_is_suggested(
    client, app_dirs: Path
) -> None:
    library = app_dirs / "Biblioteca"
    library.mkdir()
    digikam_rc_with_root(app_dirs, library)
    inbox = app_dirs / "Entrada"
    inbox.mkdir()
    saved = AppConfig(
        digikam=DigikamConfig(database=str(app_dirs / "banco" / "digikam4.db")),
        paths=PathsConfig(inbox=str(inbox)),
    )
    save_config(saved)

    body = client.get("/api/setup").json()

    assert body["steps"]["library"]["ok"] is True
    assert body["needed"] is True


def test_setup_reports_the_sidecar_check_of_the_digikamrc(client, app_dirs: Path) -> None:
    write_digikamrc(app_dirs / "localappdata", xmp_reading="false")

    sidecar = client.get("/api/setup").json()["sidecar"]

    assert sidecar["id"] == "digikamrc"
    assert sidecar["status"] == "error"
    assert sidecar["action"]


def test_setup_lists_only_the_missing_tools(client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        tools.shutil,
        "which",
        lambda name: "C:/Ferramentas/exiftool.exe" if name == "exiftool" else None,
    )

    missing = client.get("/api/setup").json()["missing_tools"]

    assert [tool["id"] for tool in missing] == ["ffmpeg"]
    assert missing[0]["action"]


def test_setup_lists_no_tool_when_both_are_found(client, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools.shutil, "which", lambda name: f"C:/Ferramentas/{name}.exe")
    assert client.get("/api/setup").json()["missing_tools"] == []


def test_the_first_patch_saves_what_the_assistant_showed(client, app_dirs: Path) -> None:
    library = app_dirs / "Biblioteca"
    library.mkdir()
    inbox = app_dirs / "Entrada"
    inbox.mkdir()
    digikam_rc_with_root(app_dirs, library)

    response = client.patch(
        "/api/config", json={"key": "paths.inbox", "value": str(inbox)}, headers=ORIGIN
    )
    assert response.status_code == 200

    assert client.get("/api/setup").json()["needed"] is False


def test_inbox_counts_use_the_inventory_walk(client, app_dirs: Path) -> None:
    inbox = app_dirs / "Entrada"
    (inbox / ".stfolder").mkdir(parents=True)
    (inbox / ".stfolder" / "ignorada.jpg").write_bytes(b"x")
    (inbox / "sub").mkdir()
    Image.new("RGB", (8, 8)).save(inbox / "foto.jpg")
    Image.new("RGB", (8, 8)).save(inbox / "sub" / "outra.png")
    (inbox / "video.mp4").write_bytes(b"x")
    (inbox / "notas.txt").write_text("x", encoding="utf-8")
    save_config(AppConfig(paths=PathsConfig(inbox=str(inbox))))

    body = client.get("/api/setup/inbox-counts").json()

    assert body == {"photos": 2, "videos": 1, "others": 1}


def test_inbox_counts_are_null_when_the_folder_does_not_exist(client, app_dirs: Path) -> None:
    assert client.get("/api/setup/inbox-counts").json() is None
    save_config(AppConfig(paths=PathsConfig(inbox=str(app_dirs / "Inexistente"))))
    assert client.get("/api/setup/inbox-counts").json() is None
