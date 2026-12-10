import sys
from pathlib import Path

import pytest

from helpers import ORIGIN
from mediatagger.browse import BrowseError, list_directory


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    root = tmp_path / "Fotos"
    (root / "Evento" / "Natal").mkdir(parents=True)
    (root / "Biblioteca").mkdir()
    (root / "digikam4.db").write_bytes(b"")
    (root / "Notas.TXT").write_text("x", encoding="utf-8")
    (root / "outro.DB").write_bytes(b"")
    return root


def test_roots_list_the_disks() -> None:
    listing = list_directory("")
    assert listing.path == ""
    assert listing.parent is None
    assert listing.entries
    assert all(entry.is_dir for entry in listing.entries)
    if sys.platform == "win32":
        assert all(entry.name.endswith(":\\") for entry in listing.entries)


def test_folder_mode_lists_only_subfolders_sorted(tree: Path) -> None:
    listing = list_directory(str(tree), "folder")
    assert [entry.name for entry in listing.entries] == ["Biblioteca", "Evento"]
    assert all(entry.is_dir for entry in listing.entries)
    assert listing.parent == str(tree.parent)


def test_file_mode_lists_folders_first_and_filters_by_extension(tree: Path) -> None:
    listing = list_directory(str(tree), "file", ".db")
    assert [entry.name for entry in listing.entries] == [
        "Biblioteca",
        "Evento",
        "digikam4.db",
        "outro.DB",
    ]
    assert not next(entry for entry in listing.entries if entry.name == "digikam4.db").is_dir


def test_file_mode_without_extension_lists_every_file(tree: Path) -> None:
    names = [entry.name for entry in list_directory(str(tree), "file").entries]
    assert {"digikam4.db", "Notas.TXT", "outro.DB"} <= set(names)


def test_entry_path_leads_to_the_next_level(tree: Path) -> None:
    evento = next(e for e in list_directory(str(tree)).entries if e.name == "Evento")
    assert [entry.name for entry in list_directory(evento.path).entries] == ["Natal"]


def test_top_of_a_disk_has_the_roots_as_parent() -> None:
    root = Path(Path.cwd().anchor)
    assert list_directory(str(root)).parent == ""


def test_missing_folder_raises(tmp_path: Path) -> None:
    with pytest.raises(BrowseError):
        list_directory(str(tmp_path / "Inexistente"))


def test_a_file_is_not_a_folder(tree: Path) -> None:
    with pytest.raises(BrowseError):
        list_directory(str(tree / "digikam4.db"))


def test_route_lists_and_reports_errors(client, tree: Path) -> None:
    response = client.get(
        "/api/browse", params={"path": str(tree), "kind": "file", "extension": "db"}
    )
    assert response.status_code == 200
    assert "digikam4.db" in [entry["name"] for entry in response.json()["entries"]]

    missing = client.get("/api/browse", params={"path": str(tree / "Inexistente")})
    assert missing.status_code == 400
    assert "Inexistente" in missing.json()["detail"]


def test_browser_only_reads(client, tree: Path) -> None:
    for method in ("POST", "PUT", "DELETE"):
        assert client.request(method, "/api/browse", headers=ORIGIN).status_code == 405
