"""Banco do estado do app (`state.sqlite`, em %LOCALAPPDATA%): SQLAlchemy e as migrations (D7)."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import DateTime, Engine, MetaData, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

from .config import state_dir

STATE_DB_NAME = "state.sqlite"
MIGRATIONS_DIR = Path(__file__).parent / "migrations"
BUSY_TIMEOUT_MS = 10_000

# Nomes de constraint previsíveis: o batch do SQLite e o autogenerate dependem deles.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UtcDateTime(TypeDecorator[datetime]):
    """Guarda o instante em UTC, sem fuso, e devolve sempre com fuso UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("O instante precisa ter fuso.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


def utc_now() -> datetime:
    return datetime.now(UTC)


def state_database_path() -> Path:
    return state_dir() / STATE_DB_NAME


def _configure_connection(connection: sqlite3.Connection, _record: object) -> None:
    # O WAL deixa a tela ler enquanto o trabalho grava; o foreign_keys liga as chaves do SQLite.
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    connection.execute("PRAGMA foreign_keys = ON")


def create_state_engine(path: Path) -> Engine:
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    event.listen(engine, "connect", _configure_connection)
    return engine


def upgrade_to_head(engine: Engine) -> None:
    """Aplica as migrations que faltam. Elas moram dentro do pacote e rodam ao abrir o app."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")


class StateDatabase:
    """O banco do estado. Nasce sem tocar o disco; `open()` cria o arquivo e migra."""

    def __init__(self) -> None:
        self._engine: Engine | None = None
        self._lock = threading.Lock()

    def open(self) -> None:
        with self._lock:
            if self._engine is None:
                engine = create_state_engine(state_database_path())
                upgrade_to_head(engine)
                self._engine = engine

    def close(self) -> None:
        with self._lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None

    @property
    def engine(self) -> Engine:
        if self._engine is None:
            raise RuntimeError("O banco do estado ainda não foi aberto.")
        return self._engine

    @contextmanager
    def session(self) -> Iterator[Session]:
        with Session(self.engine, expire_on_commit=False) as session:
            yield session
