"""create running_summaries

Revision ID: 0004_running_summaries
Revises: 0001_chat_sessions
"""

from alembic import op

revision = "0004_running_summaries"
down_revision = "0001_chat_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS running_summaries (
            session_id uuid PRIMARY KEY REFERENCES chat_sessions (id),
            summary_ciphertext bytea NOT NULL,
            covers_through_sequence bigint NOT NULL CHECK (covers_through_sequence >= 0),
            token_count integer NOT NULL CHECK (token_count >= 0),
            version integer NOT NULL DEFAULT 0
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS running_summaries")
