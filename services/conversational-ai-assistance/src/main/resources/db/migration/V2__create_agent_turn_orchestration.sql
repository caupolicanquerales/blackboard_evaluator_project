CREATE TABLE IF NOT EXISTS rolling_summaries (
    chat_session_id UUID PRIMARY KEY,
    summary_text TEXT NOT NULL,
    version BIGINT NOT NULL DEFAULT 0 CHECK (version >= 0),
    updated_at TIMESTAMPTZ NOT NULL
);
