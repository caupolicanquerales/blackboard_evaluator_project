"""create running_summaries (Conversation Memory)

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "running_summaries",
        sa.Column("session_id", sa.String(36), sa.ForeignKey("chat_sessions.id"), primary_key=True),
        sa.Column("summary_text", sa.Text, nullable=False, server_default=""),
        sa.Column("covered_through_position", sa.Integer, nullable=False, server_default="0"),
        sa.Column("token_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("version", sa.Integer, nullable=False, server_default="0"),
        sa.CheckConstraint("covered_through_position >= 0 AND token_count >= 0", name="ck_running_summaries_bounds"),
    )
