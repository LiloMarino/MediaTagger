import hashlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest

from mediatagger import journal, moves
from mediatagger.journal import Journal, JournalOperation
from mediatagger.moves import MoveResult, move_file
from mediatagger.state import StateDatabase


def write(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


@pytest.fixture
def cross_volume(monkeypatch: pytest.MonkeyPatch) -> None:
    """Força o caminho de cópia, o de quem move entre discos diferentes."""
    monkeypatch.setattr(moves, "same_volume", lambda source, destination: False)


@pytest.fixture
def database() -> Iterator[StateDatabase]:
    database = StateDatabase()
    database.open()
    yield database
    database.close()


# --- mover um arquivo -----------------------------------------------------------------------


def test_moving_in_the_same_volume_renames_creates_folders_and_keeps_the_empty_source_folder(
    tmp_path: Path,
) -> None:
    source = write(tmp_path / "entrada" / "evento" / "a.jpg", b"conteudo")
    destination = tmp_path / "duplicatas" / "evento" / "a.jpg"

    result = move_file(str(source), str(destination))

    assert result == MoveResult("done", None, sha(b"conteudo"))
    assert destination.read_bytes() == b"conteudo"
    assert not source.exists()
    assert source.parent.is_dir()


def test_an_existing_destination_is_never_overwritten(tmp_path: Path) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"novo")
    destination = write(tmp_path / "duplicatas" / "a.jpg", b"antigo")

    result = move_file(str(source), str(destination))

    assert result.status == "skipped"
    assert result.reason is not None and "já existe" in result.reason
    assert (source.read_bytes(), destination.read_bytes()) == (b"novo", b"antigo")


def test_a_destination_with_the_same_content_is_reported_as_the_same_media(
    tmp_path: Path,
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"igual")
    destination = write(tmp_path / "biblioteca" / "a.jpg", b"igual")

    result = move_file(str(source), str(destination))

    assert (result.status, result.collision) == ("skipped", "same_content")
    assert result.reason is not None and "mesmo conteúdo" in result.reason
    assert (source.read_bytes(), destination.read_bytes()) == (b"igual", b"igual")


def test_a_destination_with_other_content_is_reported_as_a_different_media(
    tmp_path: Path,
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"novo")
    destination = write(tmp_path / "biblioteca" / "a.jpg", b"antigo")

    result = move_file(str(source), str(destination))

    assert (result.status, result.collision) == ("skipped", "different_content")
    assert result.reason is not None and "outro conteúdo" in result.reason
    assert (source.read_bytes(), destination.read_bytes()) == (b"novo", b"antigo")


def test_a_free_destination_has_no_collision(tmp_path: Path) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"novo")

    result = move_file(str(source), str(tmp_path / "biblioteca" / "a.jpg"))

    assert (result.status, result.collision) == ("done", None)


def test_a_missing_source_fails_with_the_reason(tmp_path: Path) -> None:
    result = move_file(str(tmp_path / "nada.jpg"), str(tmp_path / "duplicatas" / "nada.jpg"))

    assert result.status == "failed"
    assert not (tmp_path / "duplicatas").exists()


def test_between_volumes_the_copy_is_checked_before_the_source_is_removed(
    tmp_path: Path, cross_volume: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"conteudo")
    destination = tmp_path / "duplicatas" / "a.jpg"
    original = moves.sha256_of
    source_present_at_each_hash: list[bool] = []

    def spy(path: str) -> str:
        source_present_at_each_hash.append(source.exists())
        return original(path)

    monkeypatch.setattr(moves, "sha256_of", spy)

    result = move_file(str(source), str(destination))

    assert result.status == "done"
    # O hash da origem e o da cópia são lidos com a origem ainda no lugar.
    assert source_present_at_each_hash == [True, True]
    assert destination.read_bytes() == b"conteudo"
    assert not source.exists()
    assert not (tmp_path / "duplicatas" / f"a.jpg{moves.PART_SUFFIX}").exists()


def test_a_copy_that_does_not_match_keeps_the_source_and_leaves_no_destination(
    tmp_path: Path, cross_volume: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"conteudo")
    destination = tmp_path / "duplicatas" / "a.jpg"

    def corrupt_copy(origin: str, target: str) -> None:
        Path(target).write_bytes(b"truncado")

    monkeypatch.setattr(shutil, "copy2", corrupt_copy)

    result = move_file(str(source), str(destination))

    assert result.status == "failed"
    assert source.read_bytes() == b"conteudo"
    assert not destination.exists()
    assert not (tmp_path / "duplicatas" / f"a.jpg{moves.PART_SUFFIX}").exists()


# --- o diário -------------------------------------------------------------------------------


def operations(database: StateDatabase) -> list[JournalOperation]:
    with database.session() as session:
        return list(session.query(JournalOperation).order_by(JournalOperation.id))


def test_the_operation_is_pending_in_the_journal_while_the_file_moves(
    tmp_path: Path, database: StateDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"conteudo")
    destination = tmp_path / "duplicatas" / "a.jpg"
    seen: list[tuple[str, bool]] = []
    real_move = journal.move_file

    def spy(origin: str, target: str) -> MoveResult:
        seen.append((operations(database)[-1].status, Path(origin).exists()))
        return real_move(origin, target)

    monkeypatch.setattr(journal, "move_file", spy)
    log = Journal(database)
    run_id = log.begin_run("move_duplicates")

    log.move(run_id, str(source), str(destination))

    assert seen == [("pending", True)]
    [operation] = operations(database)
    assert (operation.status, operation.sha256) == ("done", sha(b"conteudo"))


def test_the_sidecar_moves_before_the_media_and_each_is_an_operation(
    tmp_path: Path, database: StateDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"midia")
    write(tmp_path / "entrada" / "a.jpg.xmp", b"tags")
    destination = tmp_path / "duplicatas" / "a.jpg"
    sidecar_there_when_media_moves: list[bool] = []
    real_move = journal.move_file

    def spy(origin: str, target: str) -> MoveResult:
        if not origin.endswith(".xmp"):
            sidecar_there_when_media_moves.append(Path(f"{target}.xmp").exists())
        return real_move(origin, target)

    monkeypatch.setattr(journal, "move_file", spy)
    log = Journal(database)
    run_id = log.begin_run("move_duplicates")

    result = log.move_with_sidecar(run_id, str(source), str(destination))

    assert result.status == "done"
    assert sidecar_there_when_media_moves == [True]
    assert [(op.role, op.status) for op in operations(database)] == [
        ("sidecar", "done"),
        ("media", "done"),
    ]
    assert (tmp_path / "duplicatas" / "a.jpg.xmp").read_bytes() == b"tags"


def test_a_media_that_does_not_move_brings_the_sidecar_back_and_leaves_nothing_to_undo(
    tmp_path: Path, database: StateDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"midia")
    sidecar = write(tmp_path / "entrada" / "a.jpg.xmp", b"tags")
    real_move = journal.move_file

    def failing_media(origin: str, target: str) -> MoveResult:
        if origin.endswith(".xmp"):
            return real_move(origin, target)
        return MoveResult("failed", "disco cheio")

    monkeypatch.setattr(journal, "move_file", failing_media)
    log = Journal(database)
    run_id = log.begin_run("move_duplicates")

    result = log.move_with_sidecar(run_id, str(source), str(tmp_path / "duplicatas" / "a.jpg"))

    assert result.status == "failed"
    assert sidecar.read_bytes() == b"tags"
    assert [(op.role, op.status) for op in operations(database)] == [
        ("sidecar", "done"),
        ("media", "failed"),
        ("sidecar", "done"),
    ]
    with database.session() as session:
        assert journal.undoable_operations(session, run_id) == []


def test_a_destination_that_exists_skips_the_media_and_leaves_the_sidecar_in_place(
    tmp_path: Path, database: StateDatabase
) -> None:
    source = write(tmp_path / "entrada" / "a.jpg", b"midia")
    sidecar = write(tmp_path / "entrada" / "a.jpg.xmp", b"tags")
    write(tmp_path / "duplicatas" / "a.jpg", b"outra")
    log = Journal(database)
    run_id = log.begin_run("move_duplicates")

    result = log.move_with_sidecar(run_id, str(source), str(tmp_path / "duplicatas" / "a.jpg"))

    assert result.status == "skipped"
    assert source.exists() and sidecar.exists()
    assert [(op.role, op.status) for op in operations(database)] == [("media", "skipped")]
    assert os.listdir(tmp_path / "duplicatas") == ["a.jpg"]
