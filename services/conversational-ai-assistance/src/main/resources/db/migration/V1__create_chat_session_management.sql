CREATE TABLE IF NOT EXISTS chat_sessions (
    id UUID PRIMARY KEY,
    owner_user_id VARCHAR(128) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    version BIGINT NOT NULL DEFAULT 0 CHECK (version >= 0)
);

CREATE TABLE IF NOT EXISTS history_entries (
    entry_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    chat_session_id UUID NOT NULL REFERENCES chat_sessions (id),
    append_identity VARCHAR(255) NOT NULL,
    turn_id UUID,
    sequence_in_turn INTEGER CHECK (sequence_in_turn >= 1),
    kind VARCHAR(32) NOT NULL CHECK (kind IN ('USER_MESSAGE', 'TOOL_CALL', 'ASSISTANT_REPLY')),
    outcome VARCHAR(16) CHECK (outcome IN ('SUCCEEDED', 'FAILED')),
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0 CHECK (token_count >= 0),
    created_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_history_entries_session_identity UNIQUE (chat_session_id, append_identity),
    CONSTRAINT ck_history_entries_outcome CHECK ((kind = 'TOOL_CALL') = (outcome IS NOT NULL)),
    CONSTRAINT ck_history_entries_turn CHECK (kind = 'USER_MESSAGE' OR (turn_id IS NOT NULL AND sequence_in_turn IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS ix_history_entries_session_entry ON history_entries (chat_session_id, entry_id);
