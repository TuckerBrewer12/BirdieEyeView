import asyncio
import functools
import socket
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import asyncpg
import pytest
import uvloop

from database.connection import DatabasePool
from database.exceptions import DatabaseUnavailableError
from tests.integration.conftest import _get_test_database_url

pytestmark = [pytest.mark.integration, pytest.mark.asyncio]

WITH_AND_WITHOUT_LIMITS = pytest.mark.parametrize("limits", [{}, {"answer_within": 15}])


@WITH_AND_WITHOUT_LIMITS
async def test_released_connection_drops_an_unfinished_transaction(postgres_pool, limits):
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1, **limits)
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
    short_lived = functools.partial(asyncpg.create_pool, max_inactive_connection_lifetime=0.1)
    monkeypatch.setattr("database.connection.asyncpg.create_pool", short_lived)
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=2, max_size=2)
    try:
        before = await database.pool.fetchval("SELECT pg_backend_pid()")
        await asyncio.sleep(0.5)
        assert database.pool.get_idle_size() == 2
        assert await database.pool.fetchval("SELECT pg_backend_pid()") == before
    finally:
        await database.close()


@WITH_AND_WITHOUT_LIMITS
async def test_connections_carry_keepalive_options(limits):
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1, **limits)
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


@WITH_AND_WITHOUT_LIMITS
async def test_server_terminated_connection_is_replaced(postgres_pool, limits):
    database = DatabasePool()
    await database.initialize(dsn=_get_test_database_url(), min_size=1, max_size=1, **limits)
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
async def _database(**options):
    database = DatabasePool()
    await database.initialize(**{"dsn": _get_test_database_url(), **options})
    try:
        yield database.pool
    finally:
        await asyncio.wait_for(database.close(), 5)


@asynccontextmanager
async def _pool_behind_proxy(**options):
    proxy = _SilentableProxy()
    async with await asyncio.start_server(proxy.accept, "127.0.0.1", 0) as listener:
        url = urlparse(_get_test_database_url())
        address = f"{url.netloc.rpartition('@')[0]}@127.0.0.1:{listener.sockets[0].getsockname()[1]}"
        try:
            async with _database(dsn=url._replace(netloc=address).geturl(), answer_within=0.3, **options) as pool:
                yield proxy, pool
        finally:
            await proxy.stop()


@pytest.mark.parametrize("in_transaction", [False, True])
async def test_a_silent_server_costs_one_request_not_the_whole_pool(in_transaction):
    async with _pool_behind_proxy(min_size=4, max_size=4) as (proxy, pool):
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


async def test_a_server_going_silent_mid_transaction_saves_nothing(postgres_pool):
    async with _pool_behind_proxy(min_size=1, max_size=1) as (proxy, pool):
        with pytest.raises(DatabaseUnavailableError):
            async with asyncio.timeout(5), pool.acquire() as connection, connection.transaction():
                await connection.execute("INSERT INTO courses.courses (name) VALUES ('Half Saved')")
                proxy.silence_open_flows()
                await connection.execute("INSERT INTO courses.courses (name) VALUES ('Never Sent')")
        async with asyncio.timeout(5), pool.acquire() as connection:
            assert await connection.fetchval("SELECT count(*) FROM courses.courses") == 0


async def test_a_stuck_query_ends_on_the_server_and_frees_its_connection(postgres_pool):
    async with _database(answer_within=0.3, min_size=1, max_size=1) as pool:
        async with postgres_pool.acquire() as blocker, blocker.transaction():
            await blocker.execute("LOCK TABLE courses.courses IN ACCESS EXCLUSIVE MODE")
            backend = await pool.fetchval("SELECT pg_backend_pid()")
            with pytest.raises(DatabaseUnavailableError):
                await pool.fetchval("SELECT count(*) FROM courses.courses")
            assert await pool.fetchval("SELECT 1") == 1
            await asyncio.sleep(0.6)
            assert await blocker.fetchval("SELECT count(*) FROM pg_locks WHERE NOT granted AND pid = $1", backend) == 0


async def test_one_connection_closed_by_the_server_leaves_the_others_alone(postgres_pool):
    async with _database(answer_within=15, min_size=2, max_size=2) as pool:
        async with pool.acquire() as healthy:
            kept = await healthy.fetchval("SELECT pg_backend_pid()")
            with pytest.raises(DatabaseUnavailableError):
                await pool.fetchval("SELECT pg_terminate_backend(pg_backend_pid())")
        async with pool.acquire() as one, pool.acquire() as other:
            assert kept in [await connection.fetchval("SELECT pg_backend_pid()") for connection in (one, other)]


def stall(seconds):
    time.sleep(seconds)


async def test_a_busy_api_is_not_taken_for_a_silent_database():
    async def query_while_the_api_stalls():
        async with _database(answer_within=0.5, min_size=1, max_size=1) as pool:
            backend = await pool.fetchval("SELECT pg_backend_pid()")
            for pause in (0, 0.0003, 0.002):
                queries = [asyncio.create_task(pool.fetchval("SELECT $1::int + 0", n)) for n in range(3)]
                await asyncio.sleep(pause)
                stall(0.8)
                assert await asyncio.gather(*queries) == [0, 1, 2]
            assert await pool.fetchval("SELECT pg_backend_pid()") == backend

    await asyncio.to_thread(uvloop.run, query_while_the_api_stalls())


async def test_a_long_queue_for_connections_is_waited_out():
    async with _database(answer_within=0.3, min_size=1, max_size=1) as pool:
        queue = [pool.fetchval("SELECT 1 FROM pg_sleep(0.1)") for _ in range(6)]
        assert await asyncio.gather(*queue) == [1] * 6


async def test_only_a_pool_asked_to_answer_in_time_has_limits_and_errors_in_a_query_pass_through():
    settings = "SELECT current_setting('statement_timeout'), current_setting('idle_in_transaction_session_timeout')"
    async with _database(min_size=1, max_size=1) as unlimited, _database(answer_within=15, min_size=1, max_size=1) as pool:
        assert tuple(await unlimited.fetchrow(settings)) == ("0", "0")
        assert tuple(await pool.fetchrow(settings)) == ("30s", "15s")
        with pytest.raises(asyncpg.UndefinedTableError):
            await pool.fetchval("SELECT 1 FROM no_such_table")
        with pytest.raises(asyncpg.DataError):
            await pool.fetchval("SELECT $1::int", "not a number")
