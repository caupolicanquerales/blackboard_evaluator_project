"""create chat_turns

Revision ID: 0002_chat_turns
Revises: 0001_chat_sessions
"""

from alembic import op

revision = "0002_chat_turns"
down_revision = "0001_chat_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_turns (
            id uuid PRIMARY KEY,
            session_id uuid NOT NULL REFERENCES chat_sessions (id),
            client_message_id text NOT NULL,
            status varchar(16) NOT NULL
                CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
            started_at timestamptz NOT NULL,
            updated_at timestamptz NOT NULL,
            version integer NOT NULL DEFAULT 0,
            CONSTRAINT uq_chat_turns_session_client_message
                UNIQUE (session_id, client_message_id)
        )
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_turns")
