"""Faixa de semelhança da última busca de duplicatas

A rodada da busca passa a guardar o limite de pHash e a semelhança máxima com que rodou. As duas
colunas são anuláveis: a rodada de antes da migração fica sem faixa conhecida.

Revision ID: v1_0002
Revises: v1_0001
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0002"
down_revision: str | None = "v1_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("duplicate_round") as batch:
        batch.add_column(sa.Column("phash_limit", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("max_similarity", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("duplicate_round") as batch:
        batch.drop_column("max_similarity")
        batch.drop_column("phash_limit")
