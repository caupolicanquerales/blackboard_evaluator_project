CREATE TABLE IF NOT EXISTS running_summaries (
    session_id UUID NOT NULL PRIMARY KEY REFERENCES chat_sessions (id),
    summary_text TEXT NOT NULL,
    covers_through_sequence BIGINT NOT NULL CHECK (covers_through_sequence >= 0),
    version BIGINT NOT NULL DEFAULT 0
);
