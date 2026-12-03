CREATE TABLE chat_message (
    message_id      UUID                     NOT NULL,
    session_id      UUID                     NOT NULL,
    sequence_no     BIGINT                   NOT NULL,
    role            VARCHAR                  NOT NULL,
    text            TEXT                     NOT NULL,
    token_count     INTEGER                  NOT NULL,
    turn_id         UUID,
    idempotency_key VARCHAR,
    created_at      TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT pk_chat_message PRIMARY KEY (message_id),
    CONSTRAINT fk_chat_message_session FOREIGN KEY (session_id) REFERENCES chat_session (session_id),
    CONSTRAINT uk_chat_message_sequence UNIQUE (session_id, sequence_no),
    CONSTRAINT uk_chat_message_idempotency UNIQUE (session_id, idempotency_key),
    CONSTRAINT ck_chat_message_role CHECK (role IN ('user', 'tool_call', 'assistant')),
    CONSTRAINT ck_chat_message_token_count CHECK (token_count >= 0)
);
