CREATE TABLE chat_session (
    session_id    UUID                     NOT NULL,
    tenant_id     VARCHAR                  NOT NULL,
    owner_user_id VARCHAR                  NOT NULL,
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL,
    version       BIGINT                   NOT NULL DEFAULT 0,
    CONSTRAINT pk_chat_session PRIMARY KEY (session_id),
    CONSTRAINT ck_chat_session_version CHECK (version >= 0)
);

CREATE INDEX ix_chat_session_owner_keyset
    ON chat_session (tenant_id, owner_user_id, created_at, session_id);
