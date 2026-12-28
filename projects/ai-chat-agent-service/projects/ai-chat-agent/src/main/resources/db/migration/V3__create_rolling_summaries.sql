CREATE TABLE IF NOT EXISTS rolling_summaries (
    session_id VARCHAR(26) NOT NULL PRIMARY KEY,
    summary_text TEXT NOT NULL,
    covers_through_sequence BIGINT NOT NULL DEFAULT 0 CHECK (covers_through_sequence >= 0),
    version INTEGER NOT NULL DEFAULT 0 CHECK (version >= 0),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);
