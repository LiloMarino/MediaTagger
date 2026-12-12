"""Vídeo: a duração de cada vídeo no inventário

O vídeo já registrado volta à fila do inventário: o hash de conteúdo vazio faz a leitura seguinte
trazer a data, a duração e a miniatura do quadro do meio.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("inventory_item") as batch:
        batch.add_column(sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.execute("UPDATE inventory_item SET content_hash = NULL WHERE kind = 'video'")


def downgrade() -> None:
    with op.batch_alter_table("inventory_item") as batch:
        batch.drop_column("duration_seconds")
