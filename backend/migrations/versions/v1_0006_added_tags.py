"""As tags que as fotos parecidas acrescentam a um grupo já respondido

Uma tag nova aprovada passa a valer para os grupos dela: o grupo guarda a tag que entrou e o
motivo. O grupo de antes fica sem tags acrescentadas.

Revision ID: v1_0006
Revises: v1_0005
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0006"
down_revision: str | None = "v1_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("classification_group") as batch:
        batch.add_column(sa.Column("added_tags", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("classification_group") as batch:
        batch.drop_column("added_tags")
