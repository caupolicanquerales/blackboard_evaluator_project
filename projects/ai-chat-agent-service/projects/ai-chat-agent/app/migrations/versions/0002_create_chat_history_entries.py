"""create chat_history_entries (Chat History Log, append-only)

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_history_entries",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("chat_sessions.id"), nullable=False),
        sa.Column("turn_id", sa.String(64), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind IN ('user-message', 'tool-call', 'assistant-reply')", name="ck_chat_history_entries_kind"),
        sa.CheckConstraint("position >= 0", name="ck_chat_history_entries_position"),
        sa.CheckConstraint("input_tokens >= 0 AND output_tokens >= 0", name="ck_chat_history_entries_tokens"),
        sa.UniqueConstraint("session_id", "turn_id", "position", name="uq_chat_history_entries_dedup"),
    )
    op.create_index("ix_chat_history_entries_session_id_id", "chat_history_entries", ["session_id", "id"])
