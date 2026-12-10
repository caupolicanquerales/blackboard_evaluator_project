CREATE TABLE IF NOT EXISTS running_summaries (
    session_id UUID PRIMARY KEY,
    summary_text TEXT NOT NULL DEFAULT '',
    covered_through_sequence BIGINT NOT NULL DEFAULT 0 CHECK (covered_through_sequence >= 0),
    version BIGINT NOT NULL DEFAULT 0 CHECK (version >= 0)
);
