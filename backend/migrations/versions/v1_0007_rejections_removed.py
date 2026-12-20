"""A rejeição sai da revisão

A revisão só aprova: a foto rejeitada volta a "a revisar", porque a linha de rejeição sai do
rascunho e a sugestão do modelo vale de novo.

Revision ID: v1_0007
Revises: v1_0006
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "v1_0007"
down_revision: str | None = "v1_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM photo_review WHERE state = 'rejected'")


def downgrade() -> None:
    pass
