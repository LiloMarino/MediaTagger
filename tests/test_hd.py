import os
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from backend.config import AppConfig, DigikamConfig, HdConfig, PathsConfig, save_config
from backend.hd import service
from backend.hd.models import HdFile, HdRound, HdWalkFailure
from backend.hd.walk import HdSourceFile, walk_hd
from backend.inventory.models import InventoryItem
from backend.jobs import Job
from backend.state import StateDatabase
from helpers import (
    ORIGIN,
    add_album,
    add_image,
    add_root,
    create_digikam_db,
    digikam_connection,
    image_bytes,
    make_junction,
)

RUN = "/api/hd/run"
SUMMARY = "/api/hd/summary"
FAILURES = "/api/hd/failures"


@pytest.fixture
def hd(app_dirs: Path) -> Path:
    folder = app_dirs / "HD"
    folder.mkdir()
    save_config(AppConfig(hd=HdConfig(source=str(folder))))
    return folder


def put(folder: Path, name: str, content: bytes | None = None) -> Path:
    path = folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image_bytes() if content is None else content)
    return path


def run_hd(client: TestClient) -> dict:
    response = client.post(RUN, headers=ORIGIN)
    assert response.status_code == 200, response.text
    client.app.state.jobs.wait(30)  # type: ignore[attr-defined]
    return response.json()


def state(client: TestClient) -> StateDatabase:
    return client.app.state.database  # type: ignore[attr-defined]


def hd_rows(client: TestClient) -> dict[str, HdFile]:
    """Os registros do HD pelo nome do arquivo."""
    with state(client).session() as session:
        return {Path(row.path).name: row for row in session.query(HdFile)}


def names(files: list[HdSourceFile]) -> list[str]:
    return sorted(Path(file.path).name for file in files)


def categories(summary: dict) -> dict[str, tuple[int, int]]:
    return {item["category"]: (item["count"], item["bytes"]) for item in summary["categories"]}


class FailingScandir:
    """Faz `os.scandir` recusar as pastas dadas, como uma pasta sem permissão de leitura."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *folders: Path) -> None:
        self.refused = {os.path.normpath(folder) for folder in folders}
        original = os.scandir

        def scandir(path: str):
            if os.path.normpath(os.fspath(path)) in self.refused:
                raise PermissionError(13, "Permissão negada", os.fspath(path))
            return original(path)

        monkeypatch.setattr(os, "scandir", scandir)


# --- o percurso -----------------------------------------------------------------------------


def test_the_walk_skips_hidden_names_system_folders_and_excluded_folders(tmp_path: Path) -> None:
    root = tmp_path / "HD"
    put(root, "visivel.jpg")
    put(root, "Viagem/dia1.jpg")
    put(root, ".oculta/foto.jpg")
    put(root, ".foto_oculta.jpg")
    put(root, "~syncthing~chegando.jpg.tmp", b"x")
    put(root, "$RECYCLE.BIN/apagada.jpg")
    put(root, "System Volume Information/ponto.jpg")
    put(root, "lost+found/recuperada.jpg")
    put(root, ".Trash-1000/lixo.jpg")
    put(root, "Backup/copia.jpg")
    put(root, "Viagem/Rascunhos/rascunho.jpg")

    walk = walk_hd(
        str(root),
        # A barra no fim não muda a comparação, e o item vazio não exclui nada.
        [str(root / "Backup") + os.sep, str(root / "Viagem" / "Rascunhos"), ""],
    )

    assert names(walk.files) == ["dia1.jpg", "visivel.jpg"]
    assert walk.failures == []


@pytest.mark.skipif(os.name != "nt", reason="a junção é do Windows")
def test_a_junction_is_not_followed(tmp_path: Path) -> None:
    root, outside, gone = tmp_path / "HD", tmp_path / "Fora", tmp_path / "Sumiu"
    put(root, "Viagem/foto.jpg", b"x")
    put(outside, "de-fora.jpg", b"x")
    gone.mkdir()
    make_junction(root / "Volta", root)
    make_junction(root / "Atalho", outside)
    make_junction(root / "Quebrado", gone)
    gone.rmdir()

    walk = walk_hd(str(root), [])

    assert names(walk.files) == ["foto.jpg"]
    assert walk.failures == []


@pytest.mark.skipif(os.name != "nt", reason="a comparação sem maiúsculas é a do Windows")
def test_an_excluded_folder_matches_with_another_case_on_windows(tmp_path: Path) -> None:
    root = tmp_path / "HD"
    put(root, "fica.jpg")
    put(root, "Backup/sai.jpg")

    walk = walk_hd(str(root), [str(root / "BACKUP")])

    assert names(walk.files) == ["fica.jpg"]


def test_the_walk_classifies_by_extension_and_keeps_the_size(tmp_path: Path) -> None:
    root = tmp_path / "HD"
    put(root, "foto.JPG")
    put(root, "filme.mp4", b"v" * 5)
    put(root, "Docs/Relatorio.PDF", b"d" * 10)
    put(root, "programa.exe", b"e" * 3)
    put(root, "LEIAME", b"l" * 2)

    walk = walk_hd(str(root), [])

    found = {
        Path(file.path).name: (file.category, file.extension, file.size) for file in walk.files
    }
    assert found == {
        "foto.JPG": ("photo", "jpg", len(image_bytes())),
        "filme.mp4": ("video", "mp4", 5),
        "Relatorio.PDF": ("document", "pdf", 10),
        "programa.exe": ("other", "exe", 3),
        "LEIAME": ("other", "", 2),
    }


def test_a_folder_that_does_not_open_is_recorded_and_the_walk_goes_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "HD"
    put(root, "a/antes.jpg")
    put(root, "b_fechada/escondida.jpg")
    put(root, "c/depois.jpg")
    FailingScandir(monkeypatch, root / "b_fechada")

    walk = walk_hd(str(root), [])

    assert names(walk.files) == ["antes.jpg", "depois.jpg"]
    assert len(walk.failures) == 1
    failure = walk.failures[0]
    assert (failure.path, failure.is_folder) == (os.path.normpath(root / "b_fechada"), True)
    assert failure.reason.startswith("Não foi possível abrir a pasta")


def test_a_root_that_does_not_open_is_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "HD"
    put(root, "foto.jpg")
    FailingScandir(monkeypatch, root)

    walk = walk_hd(str(root), [])

    assert walk.files == []
    assert [failure.path for failure in walk.failures] == [os.path.normpath(root)]


# --- o relatório ----------------------------------------------------------------------------


def test_the_summary_counts_each_category_with_its_extensions_and_bytes(
    make_client, hd: Path
) -> None:
    put(hd, "Fotos/a.jpg")
    put(hd, "c.mp4", b"video")
    put(hd, "Docs/relatorio.pdf", b"p" * 100)
    put(hd, "Docs/outro.pdf", b"p" * 20)
    put(hd, "Docs/planilha.XLSX", b"x" * 50)
    put(hd, "notas.txt", b"t" * 10)
    put(hd, "programa.exe", b"e" * 300)
    put(hd, "LEIAME", b"l" * 7)
    client = make_client()

    run_hd(client)

    summary = client.get(SUMMARY).json()
    assert categories(summary) == {
        "photo": (1, len(image_bytes())),
        "video": (1, 5),
        "document": (4, 180),
        "other": (2, 307),
    }
    assert summary["documents"] == [
        {"extension": "pdf", "count": 2, "bytes": 120},
        {"extension": "xlsx", "count": 1, "bytes": 50},
        {"extension": "txt", "count": 1, "bytes": 10},
    ]
    assert summary["others"] == [
        {"extension": "exe", "count": 1, "bytes": 300},
        {"extension": "", "count": 1, "bytes": 7},
    ]
    # O "vídeo" não é um vídeo de verdade: não abre e fica com o motivo. Sem o banco do digiKam,
    # a rodada não compara com a Biblioteca.
    assert summary["media"] == {"total": 2, "in_library": None, "new": None, "failed": 1}
    assert summary["library_compared"] is False
    assert summary["finished_at"] is not None
    assert summary["running"] is False
    assert (summary["failed_folders"], summary["failed_entries"]) == (0, 0)


def test_only_the_content_hash_is_read_from_media(make_client, hd: Path) -> None:
    put(hd, "foto.jpg")
    put(hd, "nota.txt", b"texto")
    client = make_client()

    run_hd(client)

    rows = hd_rows(client)
    photo = rows["foto.jpg"]
    assert photo.content_hash is not None and len(photo.content_hash) == 64
    assert photo.failure_reason is None
    assert (rows["nota.txt"].content_hash, rows["nota.txt"].phash) == (None, None)


def test_a_media_that_matches_the_library_counts_as_already_there(
    make_client, hd: Path, app_dirs: Path
) -> None:
    library = app_dirs / "Biblioteca"
    (library / "2024").mkdir(parents=True)
    database = create_digikam_db(app_dirs / "digikam4.db")
    with digikam_connection(database) as connection:
        add_root(connection, 1, f"volumeid:?path={quote(library.as_posix(), safe='/:')}", "")
        add_album(connection, 1, 1, "/2024")
        add_image(connection, 1, 1, "natal.jpg")
    (library / "2024" / "natal.jpg").write_bytes(image_bytes())
    save_config(
        AppConfig(
            digikam=DigikamConfig(database=str(database)),
            hd=HdConfig(source=str(hd)),
        )
    )
    # A mesma foto com outro nome, e uma foto que não está na Biblioteca.
    put(hd, "Antigas/copia_do_natal.jpg")
    put(hd, "Antigas/nova.jpg", image_bytes((80, 60)))
    put(hd, "Antigas/quebrada.jpg", b"isto nao e uma imagem")
    client = make_client()

    run_hd(client)

    summary = client.get(SUMMARY).json()
    assert summary["media"] == {"total": 3, "in_library": 1, "new": 1, "failed": 1}
    assert summary["library_compared"] is True


def test_a_corrupted_photo_is_a_failure_and_the_inventory_goes_on(make_client, hd: Path) -> None:
    put(hd, "Evento/Natal/a_quebrada.jpg", b"isto nao e uma imagem")
    put(hd, "b_boa.jpg")
    client = make_client()

    run_hd(client)

    rows = hd_rows(client)
    assert "abrir" in (rows["a_quebrada.jpg"].failure_reason or "")
    assert rows["a_quebrada.jpg"].content_hash is None
    assert rows["b_boa.jpg"].content_hash is not None
    failures = client.get(FAILURES).json()
    assert failures["folders"] == []
    assert [item["relative_path"] for item in failures["files"]] == [
        os.path.join("Evento", "Natal", "a_quebrada.jpg")
    ]


def test_a_folder_that_does_not_open_is_reported_and_the_rest_is_counted(
    make_client, hd: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(hd, "Aberta/foto.jpg")
    put(hd, "Fechada/foto2.jpg")
    failing = FailingScandir(monkeypatch, hd / "Fechada")
    client = make_client()

    run_hd(client)

    summary = client.get(SUMMARY).json()
    assert categories(summary)["photo"][0] == 1
    assert summary["failed_folders"] == 1
    failures = client.get(FAILURES).json()
    assert [item["relative_path"] for item in failures["folders"]] == ["Fechada"]
    assert "Permissão negada" in failures["folders"][0]["reason"]

    # A pasta voltou a abrir: a falha some na rodada seguinte.
    failing.refused.clear()
    run_hd(client)

    assert client.get(SUMMARY).json()["failed_folders"] == 0
    assert categories(client.get(SUMMARY).json())["photo"][0] == 2


def test_the_summary_before_any_run_is_empty(make_client, hd: Path) -> None:
    summary = make_client().get(SUMMARY).json()

    assert categories(summary) == {
        "photo": (0, 0),
        "video": (0, 0),
        "document": (0, 0),
        "other": (0, 0),
    }
    assert summary["media"] == {"total": 0, "in_library": None, "new": None, "failed": 0}
    assert (summary["library_compared"], summary["finished_at"]) == (None, None)


# --- retomada -------------------------------------------------------------------------------


class Calls:
    """Conta as mídias cuja impressão digital foi calculada de fato."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.names: list[str] = []
        original = service.process_media

        def counting(database: StateDatabase, file: HdSourceFile) -> None:
            self.names.append(Path(file.path).name)
            original(database, file)

        monkeypatch.setattr(service, "process_media", counting)


def test_a_second_run_does_not_read_again_what_did_not_change(
    make_client, hd: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(3):
        put(hd, f"foto{number}.jpg")
    put(hd, "quebrada.jpg", b"isto nao e uma imagem")
    put(hd, "nota.txt", b"texto")
    calls = Calls(monkeypatch)
    client = make_client()

    first = run_hd(client)
    ids = {name: row.id for name, row in hd_rows(client).items()}
    second = run_hd(client)

    assert (first["done"], first["total"]) == (0, 5)
    assert (second["done"], second["total"]) == (5, 5)
    # A mídia que não abriu fica com o motivo e não é lida de novo enquanto não mudar.
    assert sorted(calls.names) == ["foto0.jpg", "foto1.jpg", "foto2.jpg", "quebrada.jpg"]
    assert {name: row.id for name, row in hd_rows(client).items()} == ids


def test_a_changed_file_is_read_again(
    make_client, hd: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(hd, "muda.jpg", image_bytes((64, 48)))
    put(hd, "igual.jpg")
    calls = Calls(monkeypatch)
    client = make_client()
    run_hd(client)
    before = hd_rows(client)["muda.jpg"]
    calls.names.clear()

    put(hd, "muda.jpg", image_bytes((200, 100)))
    run_hd(client)

    assert calls.names == ["muda.jpg"]
    after = hd_rows(client)["muda.jpg"]
    assert after.id == before.id
    assert (after.size, after.content_hash) != (before.size, before.content_hash)


def test_stopping_in_the_middle_and_running_again_does_only_what_is_missing(
    make_client, hd: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(4):
        put(hd, f"foto{number}.jpg", image_bytes((40 + number, 30)))
    holder: dict[str, TestClient] = {}
    original = service.process_media
    calls: list[str] = []

    def stopping(database: StateDatabase, file: HdSourceFile) -> None:
        calls.append(Path(file.path).name)
        original(database, file)
        if len(calls) == 1:
            holder["client"].post("/api/jobs/stop", headers=ORIGIN)

    monkeypatch.setattr(service, "process_media", stopping)
    client = make_client()
    holder["client"] = client

    run_hd(client)

    assert sorted(hd_rows(client)) == ["foto0.jpg"]
    with state(client).session() as session:
        stopped = session.query(Job).one()
        assert (stopped.kind, stopped.status, stopped.done, stopped.total) == (
            "hd_inventory",
            "stopped",
            1,
            4,
        )
        # A rodada parada não conta como completa.
        assert session.query(HdRound).count() == 0

    resumed = run_hd(client)

    assert (resumed["done"], resumed["total"]) == (1, 4)
    assert calls == ["foto0.jpg", "foto1.jpg", "foto2.jpg", "foto3.jpg"]
    assert len(hd_rows(client)) == 4


def test_a_file_that_left_the_hd_leaves_the_report(make_client, hd: Path) -> None:
    put(hd, "fica.jpg")
    gone = put(hd, "some.jpg", image_bytes((80, 60)))
    put(hd, "Docs/sai.pdf", b"p" * 10)
    client = make_client()
    run_hd(client)
    gone.unlink()
    (hd / "Docs" / "sai.pdf").unlink()

    run_hd(client)

    assert sorted(hd_rows(client)) == ["fica.jpg"]
    summary = client.get(SUMMARY).json()
    assert categories(summary)["photo"] == (1, len(image_bytes()))
    assert categories(summary)["document"] == (0, 0)
    assert summary["documents"] == []


def test_a_folder_excluded_later_leaves_the_report(make_client, hd: Path) -> None:
    put(hd, "fica.jpg")
    put(hd, "Backup/copia.jpg", image_bytes((80, 60)))
    client = make_client()
    run_hd(client)
    save_config(AppConfig(hd=HdConfig(source=str(hd), excluded=[str(hd / "Backup")])))

    run_hd(client)

    assert sorted(hd_rows(client)) == ["fica.jpg"]
    assert client.get(SUMMARY).json()["media"]["total"] == 1


def test_another_hd_folder_does_not_count_what_was_registered_outside_it(
    make_client, hd: Path, app_dirs: Path
) -> None:
    put(hd, "Antigo/foto.jpg")
    client = make_client()
    run_hd(client)
    other = app_dirs / "OutroHD"
    put(other, "nota.txt", b"texto")
    save_config(AppConfig(hd=HdConfig(source=str(other))))

    summary = client.get(SUMMARY).json()
    # A pasta nova ainda não teve uma rodada: nada conta, e a rodada antiga não vale para ela.
    assert categories(summary)["photo"] == (0, 0)
    assert summary["library_compared"] is None

    run_hd(client)

    summary = client.get(SUMMARY).json()
    assert categories(summary)["photo"] == (0, 0)
    assert categories(summary)["document"] == (1, 5)
    # O registro da pasta antiga fica no estado, fora da conta.
    assert "foto.jpg" in hd_rows(client)


# --- separado da entrada --------------------------------------------------------------------


def test_the_hd_stays_out_of_the_entry(make_client, hd: Path, app_dirs: Path) -> None:
    inbox = app_dirs / "Entrada"
    inbox.mkdir()
    save_config(AppConfig(paths=PathsConfig(inbox=str(inbox)), hd=HdConfig(source=str(hd))))
    put(hd, "foto.jpg")
    put(hd, "nota.txt", b"texto")
    client = make_client()

    run_hd(client)

    with state(client).session() as session:
        assert session.query(InventoryItem).count() == 0
        assert session.query(HdFile).count() == 2
        assert session.query(HdWalkFailure).count() == 0
    entry = client.get("/api/inventory/summary").json()
    assert (entry["photos"], entry["videos"], entry["others"]) == (0, 0, 0)
    assert entry["duplicates"] is None


# --- as rotas -------------------------------------------------------------------------------


def test_without_an_hd_folder_the_run_is_refused(make_client, app_dirs: Path) -> None:
    client = make_client()
    response = client.post(RUN, headers=ORIGIN)
    assert response.status_code == 400
    assert "pasta do HD" in response.json()["detail"]

    save_config(AppConfig(hd=HdConfig(source=str(app_dirs / "nao_existe"))))
    response = client.post(RUN, headers=ORIGIN)

    assert response.status_code == 400
    assert "não existe" in response.json()["detail"]


def test_the_run_route_asks_for_the_origin(make_client, hd: Path) -> None:
    assert make_client().post(RUN).status_code == 403
    assert make_client().post(RUN, headers={"Origin": "http://outro.test"}).status_code == 403


def test_the_hd_folders_are_saved_in_the_configuration(client: TestClient, app_dirs: Path) -> None:
    folder = str(app_dirs / "HD")
    excluded = [str(app_dirs / "HD" / "Backup"), " ", str(app_dirs / "HD" / "Backup")]

    saved = client.patch("/api/config", json={"key": "hd.source", "value": folder}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    response = client.patch(
        "/api/config", json={"key": "hd.excluded", "value": excluded}, headers=ORIGIN
    )

    assert response.status_code == 200, response.text
    assert response.json()["config"]["hd"] == {
        "source": folder,
        "excluded": [str(app_dirs / "HD" / "Backup")],
    }
