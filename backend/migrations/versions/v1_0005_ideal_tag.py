"""A tag ideal do modelo

O grupo respondido guarda a tag ideal que o modelo deu (`ideal_tag`), a rodada de avaliação guarda
essa tag e a parecença do nome dela com o da tag escondida, e a tabela `refused_tag` guarda as tags
sugeridas que a pessoa recusou. O grupo respondido antes da migração fica sem tag ideal.

Revision ID: v1_0005
Revises: v1_0004
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0005"
down_revision: str | None = "v1_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("classification_group") as batch:
        batch.add_column(sa.Column("ideal_tag", sa.String(), nullable=True))
    with op.batch_alter_table("eval_group") as batch:
        batch.add_column(sa.Column("ideal_tag", sa.String(), nullable=True))
        batch.add_column(sa.Column("ideal_similarity", sa.Double(), nullable=True))
    op.create_table(
        "refused_tag",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refused_tag")),
        sa.UniqueConstraint("key", name=op.f("uq_refused_tag_key")),
    )


def downgrade() -> None:
    op.drop_table("refused_tag")
    with op.batch_alter_table("eval_group") as batch:
        batch.drop_column("ideal_similarity")
        batch.drop_column("ideal_tag")
    with op.batch_alter_table("classification_group") as batch:
        batch.drop_column("ideal_tag")
