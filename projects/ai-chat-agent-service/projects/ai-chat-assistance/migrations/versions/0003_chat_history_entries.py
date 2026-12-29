"""create append-only chat_history_entries

Revision ID: 0003_chat_history_entries
Revises: 0002_chat_turns
"""

from alembic import op

revision = "0003_chat_history_entries"
down_revision = "0002_chat_turns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_history_entries (
            id uuid PRIMARY KEY,
            session_id uuid NOT NULL REFERENCES chat_sessions (id),
            turn_id uuid NOT NULL REFERENCES chat_turns (id),
            sequence bigint NOT NULL,
            kind varchar(16) NOT NULL
                CHECK (kind IN ('user_message', 'tool_call', 'assistant_reply')),
            content_ciphertext bytea NOT NULL,
            token_count integer NOT NULL CHECK (token_count >= 0),
            CONSTRAINT uq_chat_history_entries_session_sequence
                UNIQUE (session_id, sequence)
        )
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_append_only_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_chat_history_entries_append_only ON chat_history_entries")
    op.execute(
        """
        CREATE TRIGGER trg_chat_history_entries_append_only
        BEFORE UPDATE OR DELETE ON chat_history_entries
        FOR EACH ROW EXECUTE FUNCTION reject_append_only_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_history_entries")
    op.execute("DROP FUNCTION IF EXISTS reject_append_only_mutation()")
