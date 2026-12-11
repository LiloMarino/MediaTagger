from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from mediatagger.state import (
    MIGRATIONS_DIR,
    Base,
    StateDatabase,
    create_state_engine,
    upgrade_to_head,
)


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


def test_the_head_adds_the_sidecar_backup_to_the_journal_and_keeps_old_operations(
    tmp_path: Path,
) -> None:
    engine = create_state_engine(tmp_path / "state.sqlite")
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0007")
        connection.execute(
            text(
                "INSERT INTO journal_run (id, kind, status, started_at) "
                "VALUES (1, 'move_duplicates', 'done', '2024-01-01 00:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO journal_operation (id, run_id, role, source, destination, status) "
                "VALUES (1, 1, 'media', 'a', 'b', 'done')"
            )
        )

    upgrade_to_head(engine)

    assert head_revision() == "0008"
    columns = {column["name"] for column in inspect(engine).get_columns("journal_operation")}
    assert "backup_path" in columns
    with engine.connect() as connection:
        row = connection.execute(text("SELECT status, backup_path FROM journal_operation")).one()
        assert tuple(row) == ("done", None)
    engine.dispose()
