import asyncpg

RECENT_SCANS = 100


class AppCountsRepositoryDB:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def record_scan(self, worked: bool) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute("INSERT INTO users.scan_attempts (worked) VALUES ($1)", worked)

    async def load(self) -> dict:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT
                       (SELECT COUNT(*) FROM users.users) AS users,
                       (SELECT COUNT(*) FROM users.users WHERE email_verified) AS verified_users,
                       (SELECT COUNT(*) FROM users.users
                         WHERE created_at >= NOW() - INTERVAL '30 days') AS new_users_30_days,
                       (SELECT COUNT(DISTINCT user_id) FROM users.rounds) AS users_with_a_round,
                       (SELECT COUNT(DISTINCT user_id) FROM users.rounds
                         WHERE created_at >= NOW() - INTERVAL '30 days') AS users_with_a_round_30_days,
                       COUNT(*) FILTER (WHERE worked) AS scans_worked,
                       COUNT(*) FILTER (WHERE NOT worked) AS scans_failed,
                       MIN(created_at) AS scans_counted_since,
                       ARRAY(SELECT worked FROM (
                           SELECT id, worked FROM users.scan_attempts ORDER BY id DESC LIMIT $1
                       ) latest ORDER BY id) AS recent_scans
                   FROM users.scan_attempts""",
                RECENT_SCANS,
            )
        return dict(row)
