-- Migration 019: move a player's stats version once per transaction, not once per changed row.
BEGIN;
SET LOCAL lock_timeout = '5s';

ALTER TABLE users.stats_versions ADD COLUMN IF NOT EXISTS changed_in XID8;

CREATE OR REPLACE FUNCTION users.bump_stats_versions(user_ids UUID[])
RETURNS VOID AS $$
BEGIN
    INSERT INTO users.stats_versions AS v (user_id, changed_in)
    SELECT u.id, pg_current_xact_id() FROM users.users u
    WHERE u.id = ANY(user_ids)
      AND NOT EXISTS (
          SELECT 1 FROM users.stats_versions done
          WHERE done.user_id = u.id AND done.changed_in = pg_current_xact_id()
      )
    ORDER BY u.id
    ON CONFLICT (user_id) DO UPDATE SET version = v.version + 1, changed_in = EXCLUDED.changed_in;
END;
$$ LANGUAGE plpgsql;

COMMIT;
