"""Duplicatas: hash de conteúdo, cache da Biblioteca, marcas e a fase do trabalho

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("inventory_item") as batch:
        batch.add_column(sa.Column("content_hash", sa.String(), nullable=True))
        batch.add_column(sa.Column("phash", sa.String(), nullable=True))
        batch.add_column(sa.Column("width", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("height", sa.Integer(), nullable=True))
    with op.batch_alter_table("job") as batch:
        batch.add_column(sa.Column("phase", sa.String(), nullable=True))
    op.create_table(
        "library_hash",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=True),
        sa.Column("phash", sa.String(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_hash")),
        sa.UniqueConstraint("path", name=op.f("uq_library_hash_path")),
    )
    op.create_table(
        "duplicate_mark",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("original_path", sa.String(), nullable=False),
        sa.Column("original_location", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("distance", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_duplicate_mark_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_mark")),
        sa.UniqueConstraint("item_id", name=op.f("uq_duplicate_mark_item_id")),
    )
    op.create_table(
        "duplicate_round",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("library_compared", sa.Boolean(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_round")),
    )


def downgrade() -> None:
    op.drop_table("duplicate_round")
    op.drop_table("duplicate_mark")
    op.drop_table("library_hash")
    with op.batch_alter_table("job") as batch:
        batch.drop_column("phase")
    with op.batch_alter_table("inventory_item") as batch:
        for column in ("height", "width", "phash", "content_hash"):
            batch.drop_column(column)
