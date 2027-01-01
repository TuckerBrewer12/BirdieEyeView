import asyncio
import logging
import socket
import asyncpg
from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

logger = logging.getLogger(__name__)

KEEPALIVE_OPTIONS = (
    ("SOL_SOCKET", "SO_KEEPALIVE", 1),
    ("IPPROTO_TCP", "TCP_KEEPIDLE", 60),
    ("IPPROTO_TCP", "TCP_KEEPINTVL", 10),
    ("IPPROTO_TCP", "TCP_KEEPCNT", 3),
    ("IPPROTO_TCP", "TCP_USER_TIMEOUT", 30_000),
)


@asynccontextmanager
async def write_transaction(pool: asyncpg.Pool, connection=None) -> AsyncIterator:
    if connection is not None:
        async with connection.transaction():
            yield connection
        return
    async with pool.acquire() as conn, conn.transaction():
        yield conn


async def keep_session_state(_connection: asyncpg.Connection) -> None:
    return None


async def detect_dropped_connection(connection: asyncpg.Connection) -> None:
    transport = getattr(connection, "_transport", None)
    sock = transport.get_extra_info("socket") if transport is not None else None
    if sock is None:
        logger.warning("TCP keepalive is off: asyncpg did not expose the connection's socket")
        return
    if sock.family == getattr(socket, "AF_UNIX", None):
        return
    try:
        for level, option, value in KEEPALIVE_OPTIONS:
            if hasattr(socket, option):
                sock.setsockopt(getattr(socket, level), getattr(socket, option), value)
    except OSError as exc:
        logger.warning("TCP keepalive is incomplete: %s", type(exc).__name__)


class DatabasePool:
    def __init__(self):
        self._pool: Optional[asyncpg.Pool] = None
        self._lifecycle_lock = asyncio.Lock()

    async def initialize(
        self,
        dsn: str | None = None,
        *,
        host: str = "localhost",
        port: int = 5432,
        database: str = "golf_scorecard",
        user: str | None = None,
        password: str = "",
        min_size: int = 2,
        max_size: int = 10,
        connect_timeout: Optional[float] = None,
    ) -> None:
        async with self._lifecycle_lock:
            if self._pool is not None:
                return
            pool_kwargs = {}
            if connect_timeout is not None:
                pool_kwargs["timeout"] = max(float(connect_timeout), 1.0)
            self._pool = await asyncpg.create_pool(
                dsn=dsn,
                host=None if dsn else host,
                port=None if dsn else port,
                database=None if dsn else database,
                user=None if dsn else user,
                password=None if dsn else password,
                min_size=min_size,
                max_size=max_size,
                max_inactive_connection_lifetime=0,
                init=detect_dropped_connection,
                reset=keep_session_state,
                **pool_kwargs,
            )

    async def close(self) -> None:
        async with self._lifecycle_lock:
            if self._pool is not None:
                await self._pool.close()
                self._pool = None

    @property
    def pool(self) -> asyncpg.Pool:
        if self._pool is None:
            raise RuntimeError("Database pool not initialized. Call await db.initialize() first.")
        return self._pool

    @property
    def is_initialized(self) -> bool:
        return self._pool is not None

    async def health_check(self) -> bool:
        try:
            async with self.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            return True
        except Exception:  # noqa: BLE001
            return False


db = DatabasePool()
