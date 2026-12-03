CREATE TABLE audit_trail (
    audit_id       UUID                     NOT NULL DEFAULT gen_random_uuid(),
    actor_user_id  VARCHAR                  NOT NULL,
    action         VARCHAR                  NOT NULL,
    outcome        VARCHAR                  NOT NULL,
    recorded_at    TIMESTAMP WITH TIME ZONE NOT NULL,
    correlation_id VARCHAR                  NOT NULL,
    CONSTRAINT pk_audit_trail PRIMARY KEY (audit_id),
    CONSTRAINT ck_audit_trail_action CHECK (action IN (
        'session.create', 'session.read', 'session.forbidden',
        'message.append', 'turn.complete', 'turn.limit_reached')),
    CONSTRAINT ck_audit_trail_outcome CHECK (outcome IN (
        'allowed', 'forbidden', 'stored', 'replayed', 'completed', 'stopped'))
);
