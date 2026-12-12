"""Revisão: o rascunho de cada foto e de cada evento

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "photo_review",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("answer_status", sa.String(), nullable=False),
        sa.Column("answer_tags", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_photo_review_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photo_review")),
        sa.UniqueConstraint("item_id", name=op.f("uq_photo_review_item_id")),
    )
    op.create_table(
        "event_review",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("signature", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("tag_path", sa.String(), nullable=True),
        sa.Column("is_new", sa.Boolean(), nullable=False),
        sa.Column("answer_status", sa.String(), nullable=True),
        sa.Column("answer_event_type", sa.String(), nullable=True),
        sa.Column("answer_suggested_name", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_review")),
        sa.UniqueConstraint("signature", name=op.f("uq_event_review_signature")),
    )


def downgrade() -> None:
    op.drop_table("event_review")
    op.drop_table("photo_review")
