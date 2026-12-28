CREATE TABLE IF NOT EXISTS chat_history_entries (
    entry_id VARCHAR(26) NOT NULL PRIMARY KEY,
    session_id VARCHAR(26) NOT NULL,
    sequence BIGINT NOT NULL CHECK (sequence >= 1),
    kind VARCHAR(16) NOT NULL CHECK (kind IN ('USER_MESSAGE', 'TOOL_CALL', 'ASSISTANT_REPLY')),
    content TEXT NOT NULL,
    partial BOOLEAN NOT NULL DEFAULT FALSE,
    prompt_tokens INTEGER NOT NULL DEFAULT 0 CHECK (prompt_tokens >= 0),
    completion_tokens INTEGER NOT NULL DEFAULT 0 CHECK (completion_tokens >= 0),
    client_message_id VARCHAR(128),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_chat_history_session_sequence UNIQUE (session_id, sequence),
    CONSTRAINT uq_chat_history_session_client_message UNIQUE (session_id, client_message_id)
);
