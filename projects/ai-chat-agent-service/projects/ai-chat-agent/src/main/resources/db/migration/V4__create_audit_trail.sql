CREATE TABLE IF NOT EXISTS audit_trail (
    audit_id VARCHAR(36) NOT NULL,
    actor_user_id VARCHAR(128) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    action_name VARCHAR(64) NOT NULL,
    outcome VARCHAR(32) NOT NULL,
    occurred_at TIMESTAMP WITH TIME ZONE NOT NULL,
    correlation_id VARCHAR(64) NOT NULL,
    CONSTRAINT pk_audit_trail PRIMARY KEY (audit_id)
);
