import json
from datetime import timedelta
from typing import Any, Optional
from uuid import UUID

import asyncpg

KEPT_FOR = timedelta(hours=24)


class IdempotencyRepositoryDB:
    def __init__(self, pool: asyncpg.Pool):
        self._pool = pool

    async def claim(self, user_id: str, key: str, request_hash: str) -> Optional[asyncpg.Record]:
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "DELETE FROM users.idempotency_keys WHERE created_at < NOW() - $1::interval", KEPT_FOR
            )
            while True:
                claimed = await conn.fetchval(
                    """INSERT INTO users.idempotency_keys (user_id, key, request_hash) VALUES ($1, $2, $3)
                       ON CONFLICT DO NOTHING RETURNING key""",
                    UUID(user_id), key, request_hash,
                )
                if claimed is not None:
                    return None
                stored = await conn.fetchrow(
                    """SELECT request_hash, created_id, status_code, response FROM users.idempotency_keys
                       WHERE user_id = $1 AND key = $2""",
                    UUID(user_id), key,
                )
                if stored is not None:
                    return stored

    async def keep(self, user_id: str, key: str, created_id: str, connection: asyncpg.Connection) -> None:
        await connection.execute(
            "UPDATE users.idempotency_keys SET created_id = $3 WHERE user_id = $1 AND key = $2",
            UUID(user_id), key, UUID(created_id),
        )

    async def finish(self, user_id: str, key: str, status_code: int, response: Any) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """UPDATE users.idempotency_keys SET status_code = $3, response = $4::jsonb
                   WHERE user_id = $1 AND key = $2""",
                UUID(user_id), key, status_code, json.dumps(response),
            )

    async def release(self, user_id: str, key: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                """DELETE FROM users.idempotency_keys
               WHERE user_id = $1 AND key = $2 AND status_code IS NULL AND created_id IS NULL""",
                UUID(user_id), key,
            )
