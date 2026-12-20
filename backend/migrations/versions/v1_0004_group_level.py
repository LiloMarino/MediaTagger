"""Quem respondeu cada grupo da classificação

O grupo respondido passa a guardar o nível que o respondeu: 0 para as fotos parecidas, 1 para o
modelo de visão. Todo grupo respondido antes da migração foi resposta do modelo, então recebe 1; o
que ainda espera resposta fica sem nível.

Revision ID: v1_0004
Revises: v1_0003
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0004"
down_revision: str | None = "v1_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("classification_group") as batch:
        batch.add_column(sa.Column("level", sa.Integer(), nullable=True))
    op.execute("UPDATE classification_group SET level = 1 WHERE answered_at IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("classification_group") as batch:
        batch.drop_column("level")
