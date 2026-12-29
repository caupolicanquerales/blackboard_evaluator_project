"""create chat tables

Revision ID: 0001
Revises:
Create Date: 2026-12-29

Expand-only: creates chat_sessions, chat_history_entries and running_summaries.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.String(length=255), nullable=False),
        sa.Column("tenant_id", sa.String(length=255), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_sessions"),
        sa.CheckConstraint("version >= 0", name="ck_chat_sessions_version_nonnegative"),
    )

    op.create_table(
        "chat_history_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_history_entries"),
        sa.UniqueConstraint(
            "session_id",
            "sequence",
            name="uq_chat_history_entries_session_sequence",
        ),
        sa.CheckConstraint("sequence >= 1", name="ck_chat_history_entries_sequence_positive"),
        sa.CheckConstraint(
            "kind IN ('user_message', 'tool_call', 'assistant_reply', 'partial_reply')",
            name="ck_chat_history_entries_kind",
        ),
        sa.CheckConstraint("token_count >= 0", name="ck_chat_history_entries_token_count_nonnegative"),
    )

    op.create_table(
        "running_summaries",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("covers_through_sequence", sa.BigInteger(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("last_turn_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("session_id", name="pk_running_summaries"),
        sa.CheckConstraint(
            "covers_through_sequence >= 0",
            name="ck_running_summaries_covers_nonnegative",
        ),
        sa.CheckConstraint("token_count >= 0", name="ck_running_summaries_token_count_nonnegative"),
        sa.CheckConstraint("version >= 0", name="ck_running_summaries_version_nonnegative"),
    )


def downgrade() -> None:
    op.drop_table("running_summaries")
    op.drop_table("chat_history_entries")
    op.drop_table("chat_sessions")
