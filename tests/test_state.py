import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, inspect

from backend.config import config_path
from backend.state import (
    MIGRATIONS_DIR,
    Base,
    StateDatabase,
    UnknownStateDatabaseError,
    create_state_engine,
    state_database_path,
    upgrade_to_head,
)
from helpers import make_database_with_revision
from schema import describe_schema

# O esquema do banco do estado no ponto de partida da primeira versão, lido por `describe_schema`.
SCHEMA_SNAPSHOT = Path(__file__).parent / "data" / "schema_v1.json"
INITIAL_REVISION = "v1_0001"
HEAD_REVISION = "v1_0010"
FOLDERS_REVISION = "v1_0009"
HD_REVISION = "v1_0008"
REMOVED_REJECTIONS_REVISION = "v1_0007"
IDEAL_TAG_REVISION = "v1_0005"
REJECTION_REVISION = "v1_0006"
LEVEL_REVISION = "v1_0004"
CLEANUP_REVISION = "v1_0003"
RANGE_REVISION = "v1_0002"


def head_revision() -> str:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    return head


def test_migrations_apply_to_an_empty_database(tmp_path: Path) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_head(engine)

    tables = set(inspect(engine).get_table_names())
    assert {"job", "eval_run", "eval_item", "inventory_item", "alembic_version"} <= tables
    engine.dispose()


def upgrade_to_revision(engine: Engine, revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)


def test_the_initial_migration_creates_the_snapshot_schema(tmp_path: Path) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, INITIAL_REVISION)

    expected = json.loads(SCHEMA_SNAPSHOT.read_text(encoding="utf-8"))
    # Passa pelo JSON para comparar do mesmo jeito que o snapshot foi gravado.
    assert json.loads(json.dumps(describe_schema(engine))) == expected
    engine.dispose()


def test_models_and_migrations_agree(tmp_path: Path) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_head(engine)

    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "render_as_batch": True}
        )
        # Sem diferença: o autogenerate não teria nada para escrever.
        assert compare_metadata(context, Base.metadata) == []
    engine.dispose()


def test_applying_the_migrations_twice_changes_nothing(tmp_path: Path) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_head(engine)
    upgrade_to_head(engine)

    with engine.connect() as connection:
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [head_revision()]
    engine.dispose()


def test_opening_the_state_database_creates_the_file_in_the_state_dir(app_dirs: Path) -> None:
    database = StateDatabase()
    database.open()
    database.close()

    assert (app_dirs / "localappdata" / "mediatagger" / "state.sqlite").is_file()


def test_the_revisions_chain_from_the_initial_one_to_the_head() -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    script = ScriptDirectory.from_config(config)

    assert [item.revision for item in script.walk_revisions()] == [
        HEAD_REVISION,
        FOLDERS_REVISION,
        HD_REVISION,
        REMOVED_REJECTIONS_REVISION,
        REJECTION_REVISION,
        IDEAL_TAG_REVISION,
        LEVEL_REVISION,
        CLEANUP_REVISION,
        RANGE_REVISION,
        INITIAL_REVISION,
    ]
    assert head_revision() == HEAD_REVISION


def test_the_range_migration_keeps_the_round_of_a_database_on_the_previous_revision(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, INITIAL_REVISION)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO duplicate_round (id, library_compared, finished_at) "
            "VALUES (1, 1, '2026-12-01 10:00:00')"
        )

    upgrade_to_head(engine)

    with engine.connect() as connection:
        row = connection.exec_driver_sql(
            "SELECT library_compared, finished_at, phash_limit, max_similarity FROM duplicate_round"
        ).one()
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [HEAD_REVISION]
    # A rodada de antes segue como estava e fica sem faixa conhecida.
    assert tuple(row) == (1, "2026-12-01 10:00:00", None, None)
    engine.dispose()


def test_the_cleanup_round_migration_adds_an_empty_table_to_the_previous_revision(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, RANGE_REVISION)
    assert "cleanup_round" not in inspect(engine).get_table_names()

    upgrade_to_head(engine)

    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT * FROM cleanup_round").all()
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [HEAD_REVISION]
    # O banco de antes fica sem limites gravados até a primeira marcação.
    assert rows == []
    engine.dispose()


def test_the_level_migration_marks_the_answered_groups_as_answered_by_the_model(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, CLEANUP_REVISION)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO classification_group (id, signature, media_count, outcome, answered_at) "
            "VALUES (1, 'answered', 3, 'tag', '2026-12-01 10:00:00'), "
            "(2, 'waiting', 2, NULL, NULL)"
        )

    upgrade_to_head(engine)

    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, level FROM classification_group")
        levels = {row[0]: row[1] for row in rows}
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [HEAD_REVISION]
    # O grupo respondido antes era do modelo; o que espera resposta segue sem nível.
    assert levels == {1: 1, 2: None}
    engine.dispose()


def test_the_ideal_tag_migration_adds_the_columns_and_keeps_the_answered_groups(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, LEVEL_REVISION)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO classification_group (id, signature, media_count, outcome, level) "
            "VALUES (1, 'answered', 3, 'tag', 1)"
        )

    upgrade_to_head(engine)

    inspector = inspect(engine)
    assert {"ideal_tag"} <= {
        column["name"] for column in inspector.get_columns("classification_group")
    }
    assert {"ideal_tag", "ideal_similarity"} <= {
        column["name"] for column in inspector.get_columns("eval_group")
    }
    assert "refused_tag" in inspector.get_table_names()
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, outcome, ideal_tag FROM classification_group")
        # O grupo respondido antes da migração segue com a resposta e sem tag ideal.
        assert [tuple(row) for row in rows] == [(1, "tag", None)]
    engine.dispose()


def test_the_added_tags_migration_adds_an_empty_column_to_the_answered_groups(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, IDEAL_TAG_REVISION)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO classification_group (id, signature, media_count, outcome, level) "
            "VALUES (1, 'answered', 3, 'tag', 1)"
        )

    upgrade_to_head(engine)

    assert "added_tags" in {
        column["name"] for column in inspect(engine).get_columns("classification_group")
    }
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT id, outcome, added_tags FROM classification_group"
        )
        # O grupo respondido antes da migração segue com a resposta e sem tag acrescentada.
        assert [tuple(row) for row in rows] == [(1, "tag", None)]
    engine.dispose()


def test_the_rejections_migration_drops_the_rejected_decisions_and_keeps_the_others(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, REJECTION_REVISION)
    with engine.begin() as connection:
        for item_id in (1, 2, 3):
            connection.exec_driver_sql(
                "INSERT INTO inventory_item "
                "(id, path, kind, size, mtime_ns, has_thumbnail, missing) "
                f"VALUES ({item_id}, 'f{item_id}.jpg', 'photo', 1, 1, 0, 0)"
            )
        connection.exec_driver_sql(
            "INSERT INTO photo_review (id, item_id, state, tags, content_hash, answer_status, "
            "answer_tags) VALUES "
            "(1, 1, 'rejected', '[]', 'h1', 'tag', '[]'), "
            "(2, 2, 'edited', '[]', 'h2', 'tag', '[]'), "
            "(3, 3, 'approved', '[]', 'h3', 'tag', '[]')"
        )

    upgrade_to_head(engine)

    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT item_id, state FROM photo_review ORDER BY id")
        # A foto rejeitada volta a ser revisada; as outras decisões seguem como estavam.
        assert [tuple(row) for row in rows] == [(2, "edited"), (3, "approved")]
    engine.dispose()


def test_the_hd_migration_adds_the_empty_hd_tables_and_keeps_the_inventory(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, REMOVED_REJECTIONS_REVISION)
    assert "hd_file" not in inspect(engine).get_table_names()
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO inventory_item (id, path, size, mtime_ns, kind, has_thumbnail, missing) "
            "VALUES (1, 'Entrada/foto.jpg', 10, 20, 'photo', 0, 0)"
        )

    upgrade_to_head(engine)

    with engine.connect() as connection:
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [HEAD_REVISION]
        for table in ("hd_file", "hd_walk_failure", "hd_round"):
            assert connection.exec_driver_sql(f"SELECT * FROM {table}").all() == []
        paths = connection.exec_driver_sql("SELECT path FROM inventory_item").scalars().all()
    assert paths == ["Entrada/foto.jpg"]
    engine.dispose()


def test_the_discovery_migration_adds_the_empty_tables_and_keeps_the_jobs(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    upgrade_to_revision(engine, FOLDERS_REVISION)
    assert "discovery_run" not in inspect(engine).get_table_names()
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO job (id, kind, status, done, total, started_at) "
            "VALUES (1, 'evaluation', 'done', 3, 3, '2026-12-22 10:00:00')"
        )

    upgrade_to_head(engine)

    with engine.connect() as connection:
        version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars()
        assert version.all() == [HEAD_REVISION]
        for table in ("discovery_run", "discovery_result"):
            assert connection.exec_driver_sql(f"SELECT * FROM {table}").all() == []
        kinds = connection.exec_driver_sql("SELECT kind FROM job").scalars().all()
    assert kinds == ["evaluation"]
    engine.dispose()


def test_a_database_with_an_unknown_revision_is_refused_and_nothing_is_deleted(
    app_dirs: Path,
) -> None:
    path = state_database_path()
    make_database_with_revision(path, "0012")
    (path.parent / "mediatagger.log").write_text("log", encoding="utf-8")
    trash_file = path.parent / "trash" / "1" / "a.jpg"
    trash_file.parent.mkdir(parents=True)
    trash_file.write_bytes(b"media")

    database = StateDatabase()
    with pytest.raises(UnknownStateDatabaseError) as refusal:
        database.open()

    message = str(refusal.value)
    assert "versão de teste" in message
    assert "0012" in message
    assert str(path.parent) in message
    assert str(config_path()) in message
    # Nada foi apagado nem alterado: o banco, a lixeira e o log seguem como estavam.
    assert trash_file.read_bytes() == b"media"
    assert (path.parent / "mediatagger.log").is_file()
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [
            ("0012",)
        ]
        assert connection.execute("SELECT kind FROM job").fetchall() == [("evaluation",)]
    # O banco recusado não fica aberto: o app não chega a servir nada em cima dele.
    with pytest.raises(RuntimeError):
        _ = database.engine


def test_the_server_does_not_start_on_a_database_with_an_unknown_revision(
    app_dirs: Path,
) -> None:
    make_database_with_revision(state_database_path(), "0012")

    from fastapi.testclient import TestClient

    from backend.server import create_app
    from helpers import PORT

    with pytest.raises(UnknownStateDatabaseError), TestClient(create_app(PORT)):
        pass
