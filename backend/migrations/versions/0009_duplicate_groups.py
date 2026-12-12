"""Duplicatas em grupos: o grupo, os membros e a referência escolhida

As marcas por par viram grupos; a busca seguinte, que a tela Duplicatas pede, as recalcula do cache.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_table("duplicate_mark")
    # Sem marcas, nenhuma busca está completa: a Entrada volta a dizer que falta buscar.
    op.execute("DELETE FROM duplicate_round")
    op.create_table(
        "duplicate_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_group")),
        sa.UniqueConstraint("key", name=op.f("uq_duplicate_group_key")),
    )
    op.create_table(
        "duplicate_member",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("location", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("distance", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["duplicate_group.id"],
            name=op.f("fk_duplicate_member_group_id_duplicate_group"),
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_duplicate_member_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_member")),
        sa.UniqueConstraint("item_id", name=op.f("uq_duplicate_member_item_id")),
    )
    op.create_index(
        op.f("ix_duplicate_member_group_id"), "duplicate_member", ["group_id"], unique=False
    )
    op.create_table(
        "duplicate_reference",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_reference")),
        sa.UniqueConstraint("group_key", name=op.f("uq_duplicate_reference_group_key")),
    )


def downgrade() -> None:
    op.drop_table("duplicate_reference")
    op.drop_index(op.f("ix_duplicate_member_group_id"), table_name="duplicate_member")
    op.drop_table("duplicate_member")
    op.drop_table("duplicate_group")
    op.execute("DELETE FROM duplicate_round")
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
