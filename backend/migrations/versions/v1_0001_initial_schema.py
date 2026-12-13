"""Esquema inicial do banco do estado

O ponto de partida da primeira versão: cria direto todas as tabelas do esquema. Um banco com
outra revision é recusado na abertura (ver `UnknownStateDatabaseError`).

Revision ID: v1_0001
Revises:
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "v1_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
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
        sa.Column("kind", sa.String(), nullable=True),
        sa.Column("missing", sa.String(), nullable=True),
        sa.Column("guesses", sa.JSON(), nullable=True),
        sa.Column("alternatives", sa.JSON(), nullable=True),
        sa.Column("confidence", sa.String(), nullable=True),
        sa.Column("attention", sa.String(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=True),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_group")),
        sa.UniqueConstraint("signature", name=op.f("uq_classification_group_signature")),
    )
    op.create_table(
        "duplicate_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_group")),
        sa.UniqueConstraint("key", name=op.f("uq_duplicate_group_key")),
    )
    op.create_table(
        "duplicate_reference",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("group_key", sa.String(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_reference")),
        sa.UniqueConstraint("group_key", name=op.f("uq_duplicate_reference_group_key")),
    )
    op.create_table(
        "duplicate_round",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("library_compared", sa.Boolean(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_duplicate_round")),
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
        sa.Column("embedding_model", sa.String(), nullable=True),
        sa.Column("similar_photos", sa.Boolean(), nullable=False),
        sa.Column("index_photos", sa.Integer(), nullable=True),
        sa.Column("similar_note", sa.String(), nullable=True),
        sa.Column("simulate_approvals", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eval_run")),
    )
    op.create_table(
        "inventory_item",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=True),
        sa.Column("content_hash", sa.String(), nullable=True),
        sa.Column("phash", sa.String(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("taken_at", sa.DateTime(), nullable=True),
        sa.Column("date_source", sa.String(), nullable=True),
        sa.Column("has_thumbnail", sa.Boolean(), nullable=False),
        sa.Column("sharpness", sa.Float(), nullable=True),
        sa.Column("has_camera_data", sa.Boolean(), nullable=True),
        sa.Column("cleanup_reason", sa.String(), nullable=True),
        sa.Column("cleanup_decision", sa.String(), nullable=True),
        sa.Column("failure_reason", sa.String(), nullable=True),
        sa.Column("missing", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inventory_item")),
        sa.UniqueConstraint("path", name=op.f("uq_inventory_item_path")),
    )
    op.create_table(
        "photo_vector",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("path", sa.String(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("vector", sa.LargeBinary(), nullable=False),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("taken_at", sa.DateTime(), nullable=True),
        sa.Column("origin", sa.String(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photo_vector")),
        sa.UniqueConstraint("path", name=op.f("uq_photo_vector_path")),
    )
    op.create_table(
        "job",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("done", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("phase", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("stop_reason", sa.String(), nullable=True),
        sa.Column("notice", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
    )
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
    op.create_index(
        op.f("ix_classification_group_member_group_id"),
        "classification_group_member",
        ["group_id"],
        unique=False,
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
        "eval_group",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("starts_at", sa.DateTime(), nullable=True),
        sa.Column("ends_at", sa.DateTime(), nullable=True),
        sa.Column("calendar", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("baseline", sa.Boolean(), nullable=False),
        sa.Column("group_tag", sa.String(), nullable=True),
        sa.Column("new_tag", sa.JSON(), nullable=True),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("kind", sa.String(), nullable=True),
        sa.Column("missing", sa.String(), nullable=True),
        sa.Column("guesses", sa.JSON(), nullable=True),
        sa.Column("alternatives", sa.JSON(), nullable=True),
        sa.Column("confidence", sa.String(), nullable=True),
        sa.Column("attention", sa.String(), nullable=True),
        sa.Column("candidates", sa.JSON(), nullable=True),
        sa.Column("hidden_tag", sa.String(), nullable=True),
        sa.Column("name_similarity", sa.Double(), nullable=True),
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
    op.create_index(op.f("ix_eval_group_run_id"), "eval_group", ["run_id"], unique=False)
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
        sa.Column("backup_path", sa.String(), nullable=True),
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
            ["item_id"], ["inventory_item.id"], name=op.f("fk_photo_review_item_id_inventory_item")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photo_review")),
        sa.UniqueConstraint("item_id", name=op.f("uq_photo_review_item_id")),
    )
    op.create_table(
        "item_vector",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("size", sa.BigInteger(), nullable=False),
        sa.Column("mtime_ns", sa.BigInteger(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("vector", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"], ["inventory_item.id"], name=op.f("fk_item_vector_item_id_inventory_item")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_item_vector")),
        sa.UniqueConstraint("item_id", name=op.f("uq_item_vector_item_id")),
    )
    op.create_table(
        "excluded_tag",
        sa.Column("tag", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("tag", name=op.f("pk_excluded_tag")),
    )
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
    op.create_index(op.f("ix_eval_item_group_id"), "eval_item", ["group_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_eval_item_group_id"), table_name="eval_item")
    op.drop_table("eval_item")
    op.drop_table("excluded_tag")
    op.drop_table("item_vector")
    op.drop_table("photo_review")
    op.drop_table("kept_duplicate")
    op.drop_index(op.f("ix_journal_operation_run_id"), table_name="journal_operation")
    op.drop_table("journal_operation")
    op.drop_index(op.f("ix_eval_group_run_id"), table_name="eval_group")
    op.drop_table("eval_group")
    op.drop_index(op.f("ix_duplicate_member_group_id"), table_name="duplicate_member")
    op.drop_table("duplicate_member")
    op.drop_index(
        op.f("ix_classification_group_member_group_id"), table_name="classification_group_member"
    )
    op.drop_table("classification_group_member")
    op.drop_table("library_hash")
    op.drop_table("journal_run")
    op.drop_table("job")
    op.drop_table("photo_vector")
    op.drop_table("inventory_item")
    op.drop_table("eval_run")
    op.drop_table("duplicate_round")
    op.drop_table("duplicate_reference")
    op.drop_table("duplicate_group")
    op.drop_table("classification_group")
