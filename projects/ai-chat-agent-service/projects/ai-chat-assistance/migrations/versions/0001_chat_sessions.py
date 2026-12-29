"""create chat_sessions

Revision ID: 0001_chat_sessions
Revises:
"""

from alembic import op

revision = "0001_chat_sessions"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL,
            owner_user_id uuid NOT NULL,
            version integer NOT NULL DEFAULT 0
        )
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS ix_chat_sessions_tenant_owner_id
        ON chat_sessions (tenant_id, owner_user_id, id)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_chat_sessions_tenant_owner_id")
    op.execute("DROP TABLE IF EXISTS chat_sessions")
