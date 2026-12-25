import asyncio
import functools
import socket
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import asyncpg
import pytest

from database.connection import SERVER_TIMEOUTS, BoundedPool, DatabasePool
from database.exceptions import DatabaseUnavailableError
from tests.integration.conftest import _get_test_database_url

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]


async def test_released_connection_drops_an_unfinished_transaction(postgres_pool):
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        async with database.pool.acquire() as connection:
            await connection.transaction().start()
            await connection.execute("INSERT INTO courses.courses (name) VALUES ('Never Committed')")
        async with database.pool.acquire() as connection:
            assert not connection.is_in_transaction()
            assert await connection.fetchval("SELECT count(*) FROM courses.courses") == 0
    finally:
        await database.close()


async def test_idle_connections_stay_open(monkeypatch):
    short_lived = functools.partial(BoundedPool, max_inactive_connection_lifetime=0.1)
    monkeypatch.setattr("database.connection.BoundedPool", short_lived)
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=2, max_size=2)
    try:
        before = await database.pool.fetchval("SELECT pg_backend_pid()")
        await asyncio.sleep(0.5)
        assert database.pool.get_idle_size() == 2
        assert await database.pool.fetchval("SELECT pg_backend_pid()") == before
    finally:
        await database.close()


async def test_connections_carry_keepalive_options():
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        async with database.pool.acquire() as connection:
            sock = connection._transport.get_extra_info("socket")
            assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)
            expected = {"TCP_KEEPIDLE": 60, "TCP_KEEPINTVL": 10, "TCP_KEEPCNT": 3, "TCP_USER_TIMEOUT": 30_000}
            supported = {name: value for name, value in expected.items() if hasattr(socket, name)}
            assert {
                name: sock.getsockopt(socket.IPPROTO_TCP, getattr(socket, name)) for name in supported
            } == supported
    finally:
        await database.close()


async def test_server_terminated_connection_is_replaced(postgres_pool):
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        dropped = await database.pool.fetchval("SELECT pg_backend_pid()")
        assert await postgres_pool.fetchval("SELECT pg_terminate_backend($1)", dropped)
        for _ in range(500):
            if not database.pool.get_size():
                break
            await asyncio.sleep(0.01)
        assert await database.pool.fetchval("SELECT pg_backend_pid()") != dropped
    finally:
        await database.close()


class _SilentableProxy:
    def __init__(self):
        self._writers = []
        self._silenced = set()

    async def _forward(self, reader, writer):
        while data := await reader.read(65536):
            if writer not in self._silenced:
                writer.write(data)
        writer.close()

    async def accept(self, reader, writer):
        server = urlparse(_get_test_database_url())
        upstream_reader, upstream_writer = await asyncio.open_connection(server.hostname, server.port or 5432)
        self._writers += [writer, upstream_writer]
        await asyncio.gather(self._forward(reader, upstream_writer), self._forward(upstream_reader, writer))

    def silence_open_flows(self):
        self._silenced.update(self._writers)

    async def stop(self):
        for writer in self._writers:
            writer.transport.abort()
        await asyncio.gather(*(writer.wait_closed() for writer in self._writers), return_exceptions=True)


@asynccontextmanager
async def _pool_behind_proxy(monkeypatch, **options):
    monkeypatch.setattr("database.connection.SILENT_SERVER_TIMEOUT_SECONDS", 0.3)
    proxy, database = _SilentableProxy(), DatabasePool()
    async with await asyncio.start_server(proxy.accept, "127.0.0.1", 0) as listener:
        url = urlparse(_get_test_database_url())
        address = f"{url.netloc.rpartition('@')[0]}@127.0.0.1:{listener.sockets[0].getsockname()[1]}"
        await database.initialize(dsn=url._replace(netloc=address).geturl(), **options)
        try:
            yield proxy, database.pool
        finally:
            await asyncio.wait_for(database.close(), 5)
            await proxy.stop()


@pytest.mark.parametrize("in_transaction", [False, True])
async def test_a_silent_server_costs_one_request_not_the_whole_pool(monkeypatch, in_transaction):
    async with _pool_behind_proxy(monkeypatch, min_size=4, max_size=4) as (proxy, pool):
        proxy.silence_open_flows()
        async with asyncio.timeout(5):
            with pytest.raises(DatabaseUnavailableError):
                async with pool.acquire() as connection:
                    if in_transaction:
                        async with connection.transaction():
                            await connection.fetchval("SELECT 1")
                    else:
                        await connection.fetchval("SELECT 1")
            started = time.monotonic()
            async with pool.acquire(), pool.acquire(), pool.acquire(), pool.acquire() as last_of_four:
                assert await last_of_four.fetchval("SELECT 1") == 1
            assert time.monotonic() - started < 0.3


async def test_a_server_going_silent_mid_transaction_saves_nothing(monkeypatch, postgres_pool):
    async with _pool_behind_proxy(monkeypatch, min_size=1, max_size=1) as (proxy, pool):
        with pytest.raises(DatabaseUnavailableError):
            async with asyncio.timeout(5), pool.acquire() as connection, connection.transaction():
                await connection.execute("INSERT INTO courses.courses (name) VALUES ('Half Saved')")
                proxy.silence_open_flows()
                await connection.execute("INSERT INTO courses.courses (name) VALUES ('Never Sent')")
        async with asyncio.timeout(5), pool.acquire() as connection:
            assert await connection.fetchval("SELECT count(*) FROM courses.courses") == 0


async def test_a_stuck_query_is_cancelled_on_the_server_and_keeps_its_connection(monkeypatch, postgres_pool):
    monkeypatch.setitem(SERVER_TIMEOUTS, "statement_timeout", "200ms")
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        async with postgres_pool.acquire() as blocker, blocker.transaction():
            await blocker.execute("LOCK TABLE courses.courses IN ACCESS EXCLUSIVE MODE")
            backend = await database.pool.fetchval("SELECT pg_backend_pid()")
            with pytest.raises(DatabaseUnavailableError):
                await database.pool.fetchval("SELECT count(*) FROM courses.courses")
            assert await blocker.fetchval("SELECT count(*) FROM pg_locks WHERE NOT granted AND pid = $1", backend) == 0
            assert await database.pool.fetchval("SELECT pg_backend_pid()") == backend
    finally:
        await database.close()


async def test_waiting_for_a_free_connection_is_bounded(monkeypatch):
    monkeypatch.setattr("database.connection.ACQUIRE_TIMEOUT_SECONDS", 0.1)
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        async with database.pool.acquire():
            async with asyncio.timeout(5):
                with pytest.raises(DatabaseUnavailableError):
                    async with database.pool.acquire():
                        pass
        assert await database.pool.fetchval("SELECT 1") == 1
    finally:
        await database.close()


async def test_sessions_carry_the_server_side_limits_and_errors_in_a_query_pass_through():
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1)
    try:
        assert await database.pool.fetchval("SHOW statement_timeout") == "10s"
        assert await database.pool.fetchval("SHOW idle_in_transaction_session_timeout") == "15s"
        with pytest.raises(asyncpg.UndefinedTableError):
            await database.pool.fetchval("SELECT 1 FROM no_such_table")
        with pytest.raises(asyncpg.DataError):
            await database.pool.fetchval("SELECT $1::int", "not a number")
    finally:
        await database.close()
