CREATE TABLE IF NOT EXISTS history_entries (
    id UUID NOT NULL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES chat_sessions (id),
    turn_id UUID NOT NULL REFERENCES chat_turns (id),
    sequence_no BIGINT NOT NULL,
    kind VARCHAR(16) NOT NULL CHECK (kind IN ('USER_MESSAGE', 'TOOL_CALL', 'ASSISTANT_REPLY')),
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL CHECK (token_count >= 0),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uq_history_entries_session_sequence UNIQUE (session_id, sequence_no)
);
