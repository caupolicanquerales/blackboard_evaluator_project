CREATE TABLE IF NOT EXISTS chat_history_entries (
    entry_id VARCHAR(36) NOT NULL PRIMARY KEY,
    session_id VARCHAR(36) NOT NULL,
    position BIGINT NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_chat_history_entries_session FOREIGN KEY (session_id) REFERENCES chat_sessions (session_id),
    CONSTRAINT ck_chat_history_entries_role CHECK (role IN ('USER', 'TOOL_CALL', 'ASSISTANT')),
    CONSTRAINT ck_chat_history_entries_position CHECK (position >= 0),
    CONSTRAINT ck_chat_history_entries_token_count CHECK (token_count >= 0),
    CONSTRAINT uq_chat_history_entries_session_position UNIQUE (session_id, position)
);
