CREATE TABLE IF NOT EXISTS history_entries (
    entry_id UUID PRIMARY KEY,
    session_id UUID NOT NULL,
    turn_id UUID NOT NULL,
    sequence_number BIGINT NOT NULL CHECK (sequence_number >= 1),
    kind VARCHAR(32) NOT NULL CHECK (kind IN ('USER_MESSAGE', 'TOOL_CALL', 'ASSISTANT_REPLY')),
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL CHECK (token_count >= 0),
    client_message_id VARCHAR(128),
    occurred_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uq_history_entries_session_sequence UNIQUE (session_id, sequence_number),
    CONSTRAINT uq_history_entries_session_client_message UNIQUE (session_id, client_message_id),
    CONSTRAINT ck_history_entries_client_message_user_only CHECK (
        (kind = 'USER_MESSAGE' AND client_message_id IS NOT NULL)
        OR (kind <> 'USER_MESSAGE' AND client_message_id IS NULL)
    )
);
