"""O inventário do HD

Três tabelas novas, só do HD: os arquivos encontrados, o que o percurso não conseguiu abrir e a
última rodada completa. O inventário da entrada fica como estava.

Revision ID: v1_0008
Revises: v1_0007
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0008"
down_revision: str | None = "v1_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "hd_file",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("extension", sa.String(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=True),
        sa.Column("phash", sa.String(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hd_file")),
        sa.UniqueConstraint("path", name=op.f("uq_hd_file_path")),
    )
    op.create_table(
        "hd_walk_failure",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("is_folder", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hd_walk_failure")),
        sa.UniqueConstraint("path", name=op.f("uq_hd_walk_failure_path")),
    )
    op.create_table(
        "hd_round",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("library_compared", sa.Boolean(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hd_round")),
    )


def downgrade() -> None:
    op.drop_table("hd_round")
    op.drop_table("hd_walk_failure")
    op.drop_table("hd_file")
