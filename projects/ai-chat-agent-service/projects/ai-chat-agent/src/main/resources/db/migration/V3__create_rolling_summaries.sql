CREATE TABLE IF NOT EXISTS rolling_summaries (
    session_id VARCHAR(36) NOT NULL,
    summary_text VARCHAR(131072) NOT NULL,
    covers_through_seq BIGINT NOT NULL,
    version INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT pk_rolling_summaries PRIMARY KEY (session_id),
    CONSTRAINT ck_rolling_summaries_version CHECK (version >= 0)
);
