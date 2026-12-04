CREATE TABLE IF NOT EXISTS chat_turns (
    id UUID NOT NULL PRIMARY KEY,
    session_id UUID NOT NULL REFERENCES chat_sessions (id),
    client_message_key VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL CHECK (status IN ('IN_PROGRESS', 'STREAMING', 'COMPLETED', 'STOPPED_BY_LIMIT')),
    tool_call_count INTEGER NOT NULL DEFAULT 0 CHECK (tool_call_count BETWEEN 0 AND 5),
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    version BIGINT NOT NULL DEFAULT 0,
    CONSTRAINT uq_chat_turns_session_message_key UNIQUE (session_id, client_message_key)
);
