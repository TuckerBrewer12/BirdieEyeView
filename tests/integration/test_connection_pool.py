import asyncio
import functools
import socket

import asyncpg
import pytest

from database.connection import DatabasePool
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
