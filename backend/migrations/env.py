"""Ambiente do Alembic: o app entrega a conexão aberta; o CLI do Alembic abre o banco do estado."""

from alembic import context
from sqlalchemy.engine import Connection

from backend import jobs as _jobs  # noqa: F401  (registra a tabela no metadata)
from backend import journal as _journal  # noqa: F401
from backend.classification import models as _classification_models  # noqa: F401
from backend.evaluation import models as _evaluation_models  # noqa: F401
from backend.folders import models as _folders_models  # noqa: F401
from backend.hd import models as _hd_models  # noqa: F401
from backend.inventory import models as _inventory_models  # noqa: F401
from backend.review import models as _review_models  # noqa: F401
from backend.similarity import models as _similarity_models  # noqa: F401
from backend.state import Base, create_state_engine, state_database_path

target_metadata = Base.metadata


def _migrate(connection: Connection) -> None:
    # O SQLite não altera tabela no lugar: o batch recria a tabela com o formato novo.
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _migrate(connection)
        return
    engine = create_state_engine(state_database_path())
    with engine.begin() as new_connection:
        _migrate(new_connection)
    engine.dispose()


run_migrations()
