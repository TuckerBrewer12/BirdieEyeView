import asyncio
import functools
import logging
import socket
import asyncpg
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator, Optional

from database.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)

KEEPALIVE_OPTIONS = (
    ("SOL_SOCKET", "SO_KEEPALIVE", 1),
    ("IPPROTO_TCP", "TCP_KEEPIDLE", 60),
    ("IPPROTO_TCP", "TCP_KEEPINTVL", 10),
    ("IPPROTO_TCP", "TCP_KEEPCNT", 3),
    ("IPPROTO_TCP", "TCP_USER_TIMEOUT", 30_000),
)

SILENCE_CHECKS = 15
UNAVAILABLE_ERRORS = (
    OSError, asyncpg.PostgresConnectionError, asyncpg.OperatorInterventionError, asyncpg.TooManyConnectionsError,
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


class _Silence:
    def __init__(self, connection: asyncpg.Connection):
        self._connection = connection
        self.limit = 0.0
        self.found = False

    def __enter__(self) -> None:
        self._checks_left = SILENCE_CHECKS
        self._wait()

    def __exit__(self, *_error) -> None:
        self._timer.cancel()

    def _wait(self) -> None:
        self._timer = asyncio.get_running_loop().call_later(self.limit / SILENCE_CHECKS, self._check)

    def _check(self) -> None:
        self._checks_left -= 1
        if self._checks_left:
            self._wait()
        else:
            self.found = True
            self._connection.terminate()


def _drop_when_silent(method):
    @functools.wraps(method)
    async def run(connection, *args, **kwargs):
        with connection.silence:
            return await method(connection, *args, **kwargs)
    return run


class BoundedConnection(asyncpg.Connection):
    __slots__ = ("silence",)

    def __init__(self, *args):
        super().__init__(*args)
        self.silence = _Silence(self)

    execute = _drop_when_silent(asyncpg.Connection.execute)
    executemany = _drop_when_silent(asyncpg.Connection.executemany)
    fetch = _drop_when_silent(asyncpg.Connection.fetch)
    fetchrow = _drop_when_silent(asyncpg.Connection.fetchrow)
    fetchval = _drop_when_silent(asyncpg.Connection.fetchval)

    async def close(self, **_options) -> None:
        with suppress(TimeoutError):
            await super().close(timeout=self.silence.limit)


def _is_lost(connection) -> bool:
    try:
        return connection.is_closed()
    except asyncpg.InterfaceError:
        return True


class BoundedPool(asyncpg.Pool):
    def __init__(self, answer_within: float, **options):
        async def prepare(connection: asyncpg.Connection) -> None:
            connection.silence.limit = answer_within
            await detect_dropped_connection(connection)

        super().__init__(
            **options,
            max_queries=50_000,
            loop=None,
            record_class=asyncpg.Record,
            connection_class=BoundedConnection,
            init=prepare,
            server_settings={
                "statement_timeout": f"{2_000 * answer_within:.0f}",
                "idle_in_transaction_session_timeout": f"{1_000 * answer_within:.0f}",
            },
        )

    @asynccontextmanager
    async def acquire(self, **options) -> AsyncIterator:
        try:
            async with super().acquire(**options) as connection:
                silence = connection.silence
                try:
                    yield connection
                except Exception as exc:
                    if silence.found:
                        await self.expire_connections()
                    if not _is_lost(connection):
                        raise
                    raise DatabaseUnavailableError from exc
        except UNAVAILABLE_ERRORS as exc:
            raise DatabaseUnavailableError from exc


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
        answer_within: Optional[float] = None,
    ) -> None:
        async with self._lifecycle_lock:
            if self._pool is not None:
                return
            pool_kwargs = {}
            if connect_timeout is not None:
                pool_kwargs["timeout"] = max(float(connect_timeout), 1.0)
            if answer_within is None:
                create_pool = functools.partial(asyncpg.create_pool, init=detect_dropped_connection)
            else:
                create_pool = functools.partial(BoundedPool, answer_within)
            self._pool = await create_pool(
                dsn=dsn,
                host=None if dsn else host,
                port=None if dsn else port,
                database=None if dsn else database,
                user=None if dsn else user,
                password=None if dsn else password,
                min_size=min_size,
                max_size=max_size,
                max_inactive_connection_lifetime=0,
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
