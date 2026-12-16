"""Limites da última pré-marcação da Limpeza

Cada pré-marcação automática passa a guardar o limite de nitidez e o lado mínimo com que rodou,
numa tabela de uma linha. Um banco de antes da migração fica sem linha: os limites são desconhecidos
até a primeira marcação.

Revision ID: v1_0003
Revises: v1_0002
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0003"
down_revision: str | None = "v1_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cleanup_round",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("blur_limit", sa.Float(), nullable=False),
        sa.Column("min_side", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cleanup_round")),
    )


def downgrade() -> None:
    op.drop_table("cleanup_round")
