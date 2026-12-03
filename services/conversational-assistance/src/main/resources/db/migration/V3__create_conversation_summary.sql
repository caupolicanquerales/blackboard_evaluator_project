CREATE TABLE conversation_summary (
    session_id                 UUID    NOT NULL,
    summary_text               TEXT    NOT NULL,
    summary_token_count        INTEGER NOT NULL,
    covers_through_sequence_no BIGINT  NOT NULL,
    version                    BIGINT  NOT NULL DEFAULT 0,
    CONSTRAINT pk_conversation_summary PRIMARY KEY (session_id),
    CONSTRAINT fk_conversation_summary_session FOREIGN KEY (session_id) REFERENCES chat_session (session_id),
    CONSTRAINT ck_conversation_summary_version CHECK (version >= 0),
    CONSTRAINT ck_conversation_summary_token_count CHECK (summary_token_count >= 0)
);
