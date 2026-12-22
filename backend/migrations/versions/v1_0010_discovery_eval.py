"""A medição da descoberta de categorias

Duas tabelas novas: a medição (o CSV, as linhas com o grupo à mão e os modelos de embedding) e o
resultado de cada modelo, texto e corte.

Revision ID: v1_0010
Revises: v1_0009
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0010"
down_revision: str | None = "v1_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "discovery_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("csv_path", sa.String(), nullable=False),
        sa.Column("base_url", sa.String(), nullable=False),
        sa.Column("models", sa.JSON(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discovery_run")),
    )
    op.create_table(
        "discovery_result",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("cutoff", sa.Double(), nullable=True),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("manual_groups", sa.Integer(), nullable=False),
        sa.Column("groups", sa.Integer(), nullable=False),
        sa.Column("exact", sa.Integer(), nullable=False),
        sa.Column("predicted_pairs", sa.Integer(), nullable=False),
        sa.Column("manual_pairs", sa.Integer(), nullable=False),
        sa.Column("pair_hits", sa.Integer(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["discovery_run.id"],
            name=op.f("fk_discovery_result_run_id_discovery_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discovery_result")),
    )
    op.create_index(
        op.f("ix_discovery_result_run_id"), "discovery_result", ["run_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_discovery_result_run_id"), table_name="discovery_result")
    op.drop_table("discovery_result")
    op.drop_table("discovery_run")
