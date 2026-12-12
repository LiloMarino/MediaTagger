"""Limpeza: os sinais de cada foto, a pré-marcação de descarte e a decisão de quem usa

Os sinais (nitidez e dados de câmera do EXIF) saem do inventário e, nas fotos já registradas, da
primeira abertura da Limpeza; a pré-marcação se refaz a partir deles.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("inventory_item") as batch:
        batch.add_column(sa.Column("sharpness", sa.Float(), nullable=True))
        batch.add_column(sa.Column("has_camera_data", sa.Boolean(), nullable=True))
        batch.add_column(sa.Column("cleanup_reason", sa.String(), nullable=True))
        batch.add_column(sa.Column("cleanup_decision", sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("inventory_item") as batch:
        batch.drop_column("cleanup_decision")
        batch.drop_column("cleanup_reason")
        batch.drop_column("has_camera_data")
        batch.drop_column("sharpness")
