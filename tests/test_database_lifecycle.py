import asyncio
import socket
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from database.connection import DatabasePool, detect_dropped_connection


def _connection_over(sock):
    return SimpleNamespace(_transport=SimpleNamespace(get_extra_info={"socket": sock}.get))


@pytest.mark.asyncio
async def test_concurrent_initialization_and_close_share_one_pool(monkeypatch):
    pool = AsyncMock()

    async def create_pool(**kwargs):
        await asyncio.sleep(0)
        return pool

    factory = AsyncMock(side_effect=create_pool)
    monkeypatch.setattr("database.connection.asyncpg.create_pool", factory)
    database = DatabasePool()
    await asyncio.gather(database.initialize(), database.initialize())
    factory.assert_awaited_once()
    assert database.pool is pool
    await asyncio.gather(database.close(), database.close())
    pool.close.assert_awaited_once()
    assert not database.is_initialized


@pytest.mark.asyncio
async def test_failed_initialization_can_retry(monkeypatch):
    pool = AsyncMock()
    factory = AsyncMock(side_effect=[OSError("offline"), pool])
    monkeypatch.setattr("database.connection.asyncpg.create_pool", factory)
    database = DatabasePool()
    with pytest.raises(OSError):
        await database.initialize()
    assert not database.is_initialized
    await database.initialize()
    assert database.pool is pool
    await database.close()


@pytest.mark.asyncio
async def test_keepalive_skips_options_the_platform_lacks(monkeypatch):
    for option in ("TCP_KEEPIDLE", "TCP_USER_TIMEOUT"):
        monkeypatch.delattr(socket, option, raising=False)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        await detect_dropped_connection(_connection_over(sock))
        assert sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)
        assert sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL) == 10


@pytest.mark.asyncio
async def test_keepalive_leaves_unix_sockets_alone(caplog):
    sock = Mock(family=socket.AF_UNIX)
    await detect_dropped_connection(_connection_over(sock))
    sock.setsockopt.assert_not_called()
    assert not caplog.records


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "connection",
    [
        SimpleNamespace(),
        _connection_over(None),
        _connection_over(Mock(family=socket.AF_INET, setsockopt=Mock(side_effect=OSError("refused")))),
    ],
    ids=["no transport", "no socket", "option refused"],
)
async def test_missing_keepalive_is_logged_not_raised(connection, caplog):
    await detect_dropped_connection(connection)
    assert "TCP keepalive" in caplog.text
