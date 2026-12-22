"""O modo sem o digiKam

Duas tabelas novas: o catálogo da Biblioteca lido dos sidecars (com a data e o que já foi lido, por
tamanho e mtime) e a lista de tags que o app cuida. O modo com o digiKam não usa nenhuma delas.

Revision ID: v1_0009
Revises: v1_0008
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0009"
down_revision: str | None = "v1_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "folder_media",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("sidecar_size", sa.BigInteger(), nullable=True),
        sa.Column("sidecar_mtime_ns", sa.BigInteger(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("taken_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_folder_media")),
        sa.UniqueConstraint("path", name=op.f("uq_folder_media_path")),
    )
    op.create_table(
        "app_tag",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_app_tag")),
        sa.UniqueConstraint("path", name=op.f("uq_app_tag_path")),
    )


def downgrade() -> None:
    op.drop_table("app_tag")
    op.drop_table("folder_media")
