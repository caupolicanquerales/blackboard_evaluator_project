CREATE TABLE IF NOT EXISTS rolling_summaries (
    session_id VARCHAR(36) NOT NULL PRIMARY KEY,
    summary_text TEXT NOT NULL,
    covered_up_to_position BIGINT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    version INTEGER NOT NULL DEFAULT 0,
    CONSTRAINT fk_rolling_summaries_session FOREIGN KEY (session_id) REFERENCES chat_sessions (session_id),
    CONSTRAINT ck_rolling_summaries_covered CHECK (covered_up_to_position >= 0),
    CONSTRAINT ck_rolling_summaries_token_count CHECK (token_count >= 0 AND token_count <= 16000)
);
