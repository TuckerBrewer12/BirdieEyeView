-- Migration 019: a create's reply kept for 24 hours under its Idempotency-Key, so a retried create returns it instead of saving twice.
BEGIN;
CREATE TABLE IF NOT EXISTS users.idempotency_keys (
    user_id UUID NOT NULL REFERENCES users.users(id) ON DELETE CASCADE,
    key VARCHAR(255) NOT NULL,
    request_hash CHAR(64) NOT NULL,
    created_id UUID,
    status_code SMALLINT,
    response JSONB,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (user_id, key)
);
CREATE INDEX IF NOT EXISTS idx_idempotency_keys_created_at ON users.idempotency_keys (created_at);
COMMIT;
