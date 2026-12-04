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
