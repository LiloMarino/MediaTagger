"""Diário das operações em arquivo e as duplicatas mantidas

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "journal_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("undoes_run_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["undoes_run_id"],
            ["journal_run.id"],
            name=op.f("fk_journal_run_undoes_run_id_journal_run"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_run")),
    )
    op.create_table(
        "journal_operation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("destination", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("reverts_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["reverts_id"],
            ["journal_operation.id"],
            name=op.f("fk_journal_operation_reverts_id_journal_operation"),
        ),
        sa.ForeignKeyConstraint(
            ["run_id"], ["journal_run.id"], name=op.f("fk_journal_operation_run_id_journal_run")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_journal_operation")),
    )
    op.create_index(
        op.f("ix_journal_operation_run_id"), "journal_operation", ["run_id"], unique=False
    )
    op.create_table(
        "kept_duplicate",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_kept_duplicate_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_kept_duplicate")),
        sa.UniqueConstraint("item_id", name=op.f("uq_kept_duplicate_item_id")),
    )


def downgrade() -> None:
    op.drop_table("kept_duplicate")
    op.drop_index(op.f("ix_journal_operation_run_id"), table_name="journal_operation")
    op.drop_table("journal_operation")
    op.drop_table("journal_run")
