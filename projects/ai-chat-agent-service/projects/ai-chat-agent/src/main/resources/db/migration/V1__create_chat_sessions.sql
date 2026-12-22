CREATE TABLE IF NOT EXISTS chat_sessions (
    session_id VARCHAR(36) NOT NULL,
    user_id VARCHAR(128) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT pk_chat_sessions PRIMARY KEY (session_id),
    CONSTRAINT ck_chat_sessions_version CHECK (version >= 0)
);

CREATE INDEX IF NOT EXISTS ix_chat_sessions_owner_created
    ON chat_sessions (tenant_id, user_id, created_at, session_id);
