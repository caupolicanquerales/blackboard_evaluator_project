"""create append-only chat_audit_events

Revision ID: 0005_chat_audit_events
Revises: 0003_chat_history_entries
"""

from alembic import op

revision = "0005_chat_audit_events"
down_revision = "0003_chat_history_entries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_audit_events (
            id uuid PRIMARY KEY,
            actor text NOT NULL,
            action text NOT NULL
                CHECK (action IN (
                    'session created',
                    'message appended',
                    'turn completed',
                    'turn failed',
                    'turn cancelled',
                    'access denied'
                )),
            outcome text NOT NULL,
            occurred_at timestamptz NOT NULL
        )
        """
    )
    op.execute("DROP TRIGGER IF EXISTS trg_chat_audit_events_append_only ON chat_audit_events")
    op.execute(
        """
        CREATE TRIGGER trg_chat_audit_events_append_only
        BEFORE UPDATE OR DELETE ON chat_audit_events
        FOR EACH ROW EXECUTE FUNCTION reject_append_only_mutation()
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_audit_events")
