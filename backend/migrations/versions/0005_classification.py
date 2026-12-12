"""Classificação em lote: as respostas do modelo e o motivo da parada do trabalho

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("job") as batch:
        batch.add_column(sa.Column("stop_reason", sa.String(), nullable=True))
    op.create_table(
        "classification_result",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("suggested_tags", sa.JSON(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("raw_text", sa.String(), nullable=True),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("classified_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_classification_result_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_result")),
        sa.UniqueConstraint("item_id", name=op.f("uq_classification_result_item_id")),
    )


def downgrade() -> None:
    op.drop_table("classification_result")
    with op.batch_alter_table("job") as batch:
        batch.drop_column("stop_reason")
