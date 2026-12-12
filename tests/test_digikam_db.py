import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from backend.digikam import db
from backend.digikam.db import read_library, take_snapshot
from helpers import (
    add_album,
    add_image,
    add_root,
    add_tag,
    create_digikam_db,
    digikam_connection,
)

DRIVES = {"1a2b3c4d": "C:"}


def fake_drives() -> dict[str, str]:
    return DRIVES


def library_of(database: Path, **options):
    return read_library(database, drives=fake_drives, **options)


# --- snapshot -------------------------------------------------------------------------------


def test_snapshot_carries_what_is_still_in_the_wal_and_leaves_the_original_untouched(
    tmp_path: Path,
) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db", wal=True)
    writer = sqlite3.connect(database)
    writer.execute("PRAGMA wal_autocheckpoint = 0")
    writer.execute("INSERT INTO Tags (id, pid, name) VALUES (1, 0, 'Evento')")
    writer.commit()
    try:
        wal_file = tmp_path / "digikam4.db-wal"
        assert wal_file.stat().st_size > 0
        original = database.read_bytes()

        snapshot = take_snapshot(database)

        assert database.read_bytes() == original
        with closing(sqlite3.connect(snapshot)) as copy:
            assert copy.execute("SELECT name FROM Tags").fetchall() == [("Evento",)]
    finally:
        writer.close()


def test_snapshot_of_a_wal_database_without_the_wal_and_shm_files(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "wal.db", wal=True)
    for leftover in tmp_path.glob("wal.db-*"):
        leftover.unlink()
    original = database.read_bytes()

    snapshot = take_snapshot(database)

    assert snapshot.is_file()
    assert database.read_bytes() == original


def test_snapshot_is_a_single_file_that_never_reads_as_wal(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "wal.db", wal=True)
    snapshot = take_snapshot(database)
    with closing(sqlite3.connect(snapshot)) as copy:
        assert copy.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_snapshot_goes_to_the_state_dir_and_replaces_the_previous_one(
    tmp_path: Path, app_dirs: Path
) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    first = take_snapshot(database)
    assert first == app_dirs / "localappdata" / "mediatagger" / "digikam-snapshot.db"

    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Nova")
    second = take_snapshot(database)

    assert second == first
    assert sorted(path.name for path in first.parent.iterdir()) == ["digikam-snapshot.db"]
    with closing(sqlite3.connect(second)) as copy:
        assert copy.execute("SELECT name FROM Tags").fetchall() == [("Nova",)]


def test_a_failed_copy_keeps_the_previous_snapshot(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    snapshot = take_snapshot(database)
    before = snapshot.read_bytes()

    with pytest.raises(sqlite3.Error):
        take_snapshot(tmp_path / "nao-existe.db")

    assert snapshot.read_bytes() == before
    assert sorted(path.name for path in snapshot.parent.iterdir()) == ["digikam-snapshot.db"]


def test_each_read_takes_a_new_snapshot(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    assert library_of(database, with_items=False).tags == ()

    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")

    assert [tag.path for tag in library_of(database, with_items=False).tags] == ["Evento"]


# --- árvore de tags -------------------------------------------------------------------------


def test_tag_path_is_built_from_the_pids_with_the_exact_names(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Álbum")
        add_tag(connection, 2, 1, "Viagem")
        add_tag(connection, 3, 2, "praia")
        add_tag(connection, 4, 0, "Outro")

    tags = {tag.id: tag for tag in library_of(database).tags}

    assert tags[1].path == "Álbum"
    assert tags[1].pid == 0
    assert tags[3].path == "Álbum/Viagem/praia"
    assert tags[3].pid == 2
    assert tags[4].path == "Outro"


def test_tag_with_a_missing_parent_or_a_cycle_does_not_hang(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 99, "Órfã")
        add_tag(connection, 2, 3, "A")
        add_tag(connection, 3, 2, "B")

    assert {tag.id: tag.path for tag in library_of(database).tags}[1] == "Órfã"


@pytest.fixture
def tagged_database(tmp_path: Path) -> Path:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        # Nó do meio e tag sem foto: ficam.
        add_tag(connection, 1, 0, "Evento")
        add_tag(connection, 2, 1, "Natal")
        add_tag(connection, 40, 0, "Vazia")
        # Ramo interno: a raiz tem a propriedade; o filho só herda.
        add_tag(connection, 10, 0, "_Digikam_Internal_Tags_", "internalTag")
        add_tag(connection, 11, 10, "Color Label")
        # Ramo de pessoas: a raiz não tem propriedade nenhuma.
        add_tag(connection, 20, 0, "Pessoas")
        add_tag(connection, 21, 20, "Ana", "person")
        add_tag(connection, 22, 20, "Bia", "unknownPerson")
        add_tag(connection, 23, 20, "Cris", "unconfirmedPerson")
        add_tag(connection, 24, 20, "Dani", "ignoredPerson")
        # Filhos de pessoa e de outro tipo: o nó fica.
        add_tag(connection, 30, 0, "Misto")
        add_tag(connection, 31, 30, "Eva", "person")
        add_tag(connection, 32, 30, "Lugar")
        # Só pessoas, em dois níveis: o grupo e o subgrupo saem.
        add_tag(connection, 50, 0, "Grupo")
        add_tag(connection, 51, 50, "Subgrupo")
        add_tag(connection, 52, 51, "Fulano", "person")
    return database


def test_suggestible_tags_are_the_leaves_and_drop_internal_and_people(
    tagged_database: Path,
) -> None:
    library = library_of(tagged_database)

    assert [tag.path for tag in library.suggestible_tags] == [
        "Evento/Natal",
        "Misto/Lugar",
        "Vazia",
    ]
    assert len(library.tags) == 16


def test_a_parent_with_no_direct_use_leaves_the_list_and_one_with_direct_use_stays(
    tmp_path: Path,
) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")
        add_tag(connection, 2, 1, "Natal")
        add_tag(connection, 3, 0, "Lugar")
        add_tag(connection, 4, 3, "Praia")
        add_root(connection, 1, "volumeid:?uuid=1a2b3c4d", "/Fotos/Biblioteca")
        add_album(connection, 1, 1, "/")
        # Lugar recebe uma mídia direto; Evento só tem mídia nos filhos.
        add_image(connection, 1, 1, "a.jpg", 3)
        add_image(connection, 2, 1, "b.jpg", 2)
        # A mídia fora da coleção (status diferente de 1) não conta como uso.
        add_image(connection, 3, 1, "c.jpg", 1, status=4)

    library = library_of(database)
    suggestible = {tag.path: tag.usage for tag in library.suggestible_tags}

    assert suggestible == {"Evento/Natal": 1, "Lugar": 1, "Lugar/Praia": 0}
    assert {tag.path for tag in library.branch_tags} == {"Evento", "Lugar"}


def test_a_parent_given_together_with_a_child_on_the_same_media_is_not_a_direct_use(
    tmp_path: Path,
) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")
        add_tag(connection, 2, 1, "Natal")
        add_tag(connection, 3, 0, "Trabalho")
        add_tag(connection, 4, 3, "Projeto")
        add_root(connection, 1, "volumeid:?uuid=1a2b3c4d", "/Fotos/Biblioteca")
        add_album(connection, 1, 1, "/")
        # Evento vem junto com a filha Natal; Trabalho é dado sozinho.
        add_image(connection, 1, 1, "a.jpg", 2, 1)
        add_image(connection, 2, 1, "b.jpg", 3)

    library = library_of(database)
    suggestible = {tag.path: tag.usage for tag in library.suggestible_tags}

    assert suggestible == {"Evento/Natal": 1, "Trabalho": 1, "Trabalho/Projeto": 0}


def test_internal_branch_is_dropped_with_its_descendants(tagged_database: Path) -> None:
    paths = {tag.path for tag in library_of(tagged_database).suggestible_tags}
    assert not any("Internal" in path or "Color Label" in path for path in paths)


def test_each_person_property_drops_the_tag(tagged_database: Path) -> None:
    paths = {tag.path for tag in library_of(tagged_database).suggestible_tags}
    assert paths.isdisjoint({f"Pessoas/{name}" for name in ("Ana", "Bia", "Cris", "Dani")})


def test_the_root_of_the_people_branch_has_no_property_and_leaves_by_its_descendants(
    tagged_database: Path,
) -> None:
    paths = {tag.path for tag in library_of(tagged_database).suggestible_tags}
    assert "Pessoas" not in paths
    assert {"Grupo", "Grupo/Subgrupo"}.isdisjoint(paths)


def test_a_node_with_person_and_non_person_children_stays(tagged_database: Path) -> None:
    paths = {tag.path for tag in library_of(tagged_database).suggestible_tags}
    assert "Misto/Lugar" in paths
    assert "Misto/Eva" not in paths


def test_person_tags_are_the_people_and_the_node_that_has_only_people_below(
    tagged_database: Path,
) -> None:
    paths = {tag.path for tag in library_of(tagged_database).person_tags}

    assert paths == {
        "Pessoas",
        "Pessoas/Ana",
        "Pessoas/Bia",
        "Pessoas/Cris",
        "Pessoas/Dani",
        "Misto/Eva",
        "Grupo",
        "Grupo/Subgrupo",
        "Grupo/Subgrupo/Fulano",
    }


# --- itens e raízes -------------------------------------------------------------------------


def media_database(tmp_path: Path) -> Path:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_tag(connection, 1, 0, "Evento")
        add_tag(connection, 2, 1, "Natal")
        add_tag(connection, 3, 0, "Pessoas")
        add_tag(connection, 4, 3, "Ana", "person")
        add_root(connection, 1, "volumeid:?uuid=1a2b3c4d", "/Fotos/Biblioteca")
        add_album(connection, 1, 1, "/")
        add_album(connection, 2, 1, "/2024")
        add_image(connection, 1, 1, "raiz.jpg")
        add_image(connection, 2, 2, "natal.jpg", 2, 4)
        add_image(connection, 3, 2, "festa.mp4", 2, category=2)
        add_image(connection, 4, 2, "saiu.jpg", 2, status=4)
        add_image(connection, 5, 2, "som.mp3", category=3)
    return database


def test_items_are_only_the_visible_photos_and_videos_with_their_tags_and_disk_path(
    tmp_path: Path,
) -> None:
    items = library_of(media_database(tmp_path)).items

    assert [(item.kind, item.path, item.tags) for item in items] == [
        ("photo", Path("C:/Fotos/Biblioteca/raiz.jpg"), ()),
        ("photo", Path("C:/Fotos/Biblioteca/2024/natal.jpg"), ("Evento/Natal", "Pessoas/Ana")),
        ("video", Path("C:/Fotos/Biblioteca/2024/festa.mp4"), ("Evento/Natal",)),
    ]


def test_items_with_status_other_than_one_are_left_out(tmp_path: Path) -> None:
    items = library_of(media_database(tmp_path)).items
    assert "saiu.jpg" not in {item.path.name for item in items}


def test_reading_without_items_returns_the_catalog_only(tmp_path: Path) -> None:
    library = library_of(media_database(tmp_path), with_items=False)
    assert library.items == ()
    assert len(library.tags) == 4
    assert len(library.roots) == 1


def test_root_is_resolved_by_the_volume_serial_with_the_fake_map(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_root(connection, 1, "volumeid:?uuid=1a2b3c4d", "/Fotos/Biblioteca")
        add_root(connection, 2, "volumeid:?uuid=1A2B3C4D&fileuuid=%7Babc%7D", "/Outra")

    roots = library_of(database).roots

    assert [root.path for root in roots] == [Path("C:/Fotos/Biblioteca"), Path("C:/Outra")]
    assert roots[0].identifier == "volumeid:?uuid=1a2b3c4d"
    assert roots[0].specific_path == "/Fotos/Biblioteca"


def test_root_with_a_path_identifier_uses_the_path_directly(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_root(connection, 1, "volumeid:?path=D:/Midia%20Nova", "/Fotos")

    # O mapa de discos fica vazio: a forma `path=` não depende dele.
    library = read_library(database, drives=dict)

    assert library.roots[0].path == Path("D:/Midia Nova/Fotos")
    assert library.warnings == ()


def test_unresolved_root_warns_and_leaves_its_items_out(tmp_path: Path) -> None:
    database = media_database(tmp_path)
    with digikam_connection(database) as connection:
        add_root(connection, 2, "volumeid:?uuid=ffffffff", "/Disco/Ausente")
        add_album(connection, 3, 2, "/")
        add_image(connection, 6, 3, "longe.jpg")

    library = library_of(database)

    assert library.roots[1].path is None
    assert any("/Disco/Ausente" in warning for warning in library.warnings)
    assert "longe.jpg" not in {item.path.name for item in library.items}
    assert len(library.items) == 3


def test_root_with_an_unknown_identifier_form_is_unresolved(tmp_path: Path) -> None:
    database = create_digikam_db(tmp_path / "digikam4.db")
    with digikam_connection(database) as connection:
        add_root(connection, 1, "networkshareid:?mountpath=/mnt", "/Fotos")

    assert library_of(database).roots[0].path is None


# --- versão do esquema ----------------------------------------------------------------------


def test_tested_schema_version_has_no_warning(tmp_path: Path) -> None:
    library = library_of(create_digikam_db(tmp_path / "digikam4.db", version="16"))
    assert library.schema_version == "16"
    assert library.warnings == ()


def test_a_different_schema_version_reads_on_with_a_warning(tmp_path: Path) -> None:
    library = library_of(create_digikam_db(tmp_path / "digikam4.db", version="13"))
    assert library.schema_version == "13"
    assert len(library.warnings) == 1
    assert "13" in library.warnings[0]
    assert db.TESTED_DB_VERSION in library.warnings[0]


def test_a_missing_schema_version_has_no_value_and_a_warning(tmp_path: Path) -> None:
    library = library_of(create_digikam_db(tmp_path / "digikam4.db", version=None))
    assert library.schema_version is None
    assert library.warnings
