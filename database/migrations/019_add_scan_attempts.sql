-- Migration 019: remember whether each scan worked, so the dashboard can tally them.
BEGIN;

CREATE TABLE IF NOT EXISTS users.scan_attempts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    worked BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
