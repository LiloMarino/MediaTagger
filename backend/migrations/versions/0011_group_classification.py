"""Classificação por grupo: os grupos pelo tempo, a resposta por grupo e a revisão por mídia

O estado de classificação, eventos e revisão recomeça do zero: as tabelas antigas saem e as novas
nascem vazias, sem converter nada.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in (
        "event_review",
        "photo_review",
        "event_member",
        "event",
        "classification_result",
        "eval_item",
        "eval_run",
    ):
        op.drop_table(table)

    op.create_table(
        "classification_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("signature", sa.String(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=True),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("media_count", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=True),
        sa.Column("tag", sa.String(), nullable=True),
        sa.Column("new_branch", sa.String(), nullable=True),
        sa.Column("new_name", sa.String(), nullable=True),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("raw_text", sa.String(), nullable=True),
        sa.Column("model", sa.String(), nullable=True),
        sa.Column("calls", sa.Integer(), nullable=True),
        sa.Column("calendar", sa.JSON(), nullable=True),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_group")),
        sa.UniqueConstraint("signature", name=op.f("uq_classification_group_signature")),
    )
    op.create_table(
        "classification_group_member",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(), nullable=False),
        sa.Column("content_tag", sa.String(), nullable=True),
        sa.Column("suggested_tags", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["classification_group.id"],
            name=op.f("fk_classification_group_member_group_id_classification_group"),
        ),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["inventory_item.id"],
            name=op.f("fk_classification_group_member_item_id_inventory_item"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_group_member")),
        sa.UniqueConstraint("item_id", name=op.f("uq_classification_group_member_item_id")),
    )
    with op.batch_alter_table("classification_group_member") as batch:
        batch.create_index(
            batch.f("ix_classification_group_member_group_id"), ["group_id"], unique=False
        )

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
        "eval_run",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("base_url", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("max_side", sa.Integer(), nullable=False),
        sa.Column("tag_paths", sa.JSON(), nullable=False),
        sa.Column("branches", sa.JSON(), nullable=False),
        sa.Column("requested_size", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("mosaic_size", sa.Integer(), nullable=False),
        sa.Column("use_calendar", sa.Boolean(), nullable=False),
        sa.Column("events_branch", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_run")),
    )
    op.create_table(
        "eval_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=True),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("calendar", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("group_tag", sa.String(), nullable=True),
        sa.Column("new_tag", sa.JSON(), nullable=True),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("calls", sa.Integer(), nullable=True),
        sa.Column("seconds", sa.Double(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("raw_text", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["eval_run.id"],
            name=op.f("fk_eval_group_run_id_eval_run"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_group")),
    )
    with op.batch_alter_table("eval_group") as batch:
        batch.create_index(batch.f("ix_eval_group_run_id"), ["run_id"], unique=False)
    op.create_table(
        "eval_item",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_id", sa.Integer(), nullable=False),
        sa.Column("digikam_image_id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("true_tags", sa.JSON(), nullable=False),
        sa.Column("content_tag", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["eval_group.id"],
            name=op.f("fk_eval_item_group_id_eval_group"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_item")),
    )
    with op.batch_alter_table("eval_item") as batch:
        batch.create_index(batch.f("ix_eval_item_group_id"), ["group_id"], unique=False)


def downgrade() -> None:
    raise NotImplementedError("O estado recomeçado do zero não volta ao formato antigo.")
