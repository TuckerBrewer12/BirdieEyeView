-- Migration 017: drop users.scorecard_scans and the unused round columns (weather, adjusted gross score, score differential).
-- destructive: approved
BEGIN;
SET LOCAL lock_timeout = '5s';
DROP TABLE IF EXISTS users.scorecard_scans;
DROP INDEX IF EXISTS users.idx_rounds_differential;
ALTER TABLE users.rounds
    DROP COLUMN IF EXISTS weather_conditions,
    DROP COLUMN IF EXISTS adjusted_gross_score,
    DROP COLUMN IF EXISTS score_differential;
COMMIT;
