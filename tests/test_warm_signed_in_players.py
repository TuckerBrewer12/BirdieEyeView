import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from api import stats_answers


@pytest.mark.asyncio
async def test_the_latest_signed_in_players_that_fit_are_warmed_with_the_latest_kept_longest(monkeypatch):
    warmed = []
    monkeypatch.setattr(stats_answers, "warm", AsyncMock(side_effect=lambda db, histories, user_id: warmed.append(user_id)))
    monkeypatch.setattr(stats_answers, "WARM_PAUSE_SECONDS", 0)
    players = [("newest", 100), ("middle", 100), ("oldest", 100)]
    db = SimpleNamespace(users=SimpleNamespace(get_signed_in_players=AsyncMock(return_value=players)))

    await stats_answers.warm_signed_in_players(db, SimpleNamespace(rounds_kept=250))

    assert warmed == ["middle", "newest"]


@pytest.mark.asyncio
async def test_players_who_open_the_app_together_are_warmed_one_at_a_time():
    running, most_at_once = 0, 0

    async def get_user(_):
        nonlocal running, most_at_once
        running += 1
        most_at_once = max(most_at_once, running)
        await asyncio.sleep(0)
        running -= 1

    db = SimpleNamespace(users=SimpleNamespace(get_user=AsyncMock(side_effect=get_user)))
    histories = SimpleNamespace(warming=asyncio.Lock())

    await asyncio.gather(*(stats_answers.warm(db, histories, player) for player in ("alice", "bob", "carol")))

    assert (db.users.get_user.await_count, most_at_once) == (3, 1)


@pytest.mark.asyncio
async def test_a_warm_up_that_never_ends_gives_up_its_turn(monkeypatch):
    monkeypatch.setattr(stats_answers, "WARM_TURN_SECONDS", 0.01)
    started = []

    async def get_user(player):
        started.append(player)
        if player == "stuck":
            await asyncio.Event().wait()

    db, histories = SimpleNamespace(users=SimpleNamespace(get_user=get_user)), SimpleNamespace(warming=asyncio.Lock())
    async with asyncio.timeout(2):
        await asyncio.gather(*(stats_answers.warm(db, histories, player) for player in ("stuck", "next")))

    assert started == ["stuck", "next"]
