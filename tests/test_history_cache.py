import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest

from analytics.history_cache import HistoryCache
from analytics.player_history import ANSWERS_KEPT, PlayerHistory
from tests.analytics_builders import par_round
from tests.helpers import make_user

DAY = date(2026, 12, 21)


class _Source:
    def __init__(self, rounds_each=0):
        self.version = 0
        self.calls = []
        self.release: asyncio.Event | None = None
        self.rounds_each = rounds_each

    async def get_stats_version(self, user_id):
        self.calls.append(("version", user_id))
        return self.version

    async def get_rounds_for_user(self, user_id, *, limit):
        self.calls.append(("rounds", user_id))
        if self.release is not None:
            await self.release.wait()
        return [par_round(round_id=f"{user_id}-{n}") for n in range(self.rounds_each)]

    async def get_latest_rounds_for_user(self, user_id, *, limit):
        self.calls.append(("latest", user_id))
        return []

    def round_reads(self):
        return [call for call in self.calls if call[0] == "rounds"]


def _cache(source, today=lambda: DAY, rounds=2_000):
    return HistoryCache(source, today=today, rounds=rounds)


@pytest.mark.asyncio
async def test_unchanged_rounds_are_read_once_after_the_version_and_the_same_history_comes_back():
    source, user = _Source(), make_user(uuid4())
    cache = _cache(source)

    first, again = await cache.load(user), await cache.load(user)

    assert again is first
    assert source.calls == [("version", user.id), ("rounds", user.id), ("version", user.id)]


@pytest.mark.asyncio
async def test_a_new_version_a_new_day_or_a_new_goal_reads_the_rounds_again():
    source, user = _Source(), make_user(uuid4())
    days = iter([DAY, DAY, DAY + timedelta(days=1), DAY + timedelta(days=1), DAY + timedelta(days=1)])
    cache = _cache(source, today=lambda: next(days))

    first = await cache.load(user)
    source.version = 1
    second = await cache.load(user)
    third = await cache.load(user)
    renamed = await cache.load(user.model_copy(update={"name": "Renamed"}))
    with_goal = await cache.load(user.model_copy(update={"scoring_goal": 80}))

    assert len({id(first), id(second), id(third), id(with_goal)}) == 4
    assert renamed is third
    assert len(source.round_reads()) == 4


@pytest.mark.asyncio
async def test_requests_that_miss_together_read_the_rounds_once():
    source, user = _Source(), make_user(uuid4())
    source.release = asyncio.Event()
    cache = _cache(source)

    waiting = [asyncio.create_task(cache.load(user)) for _ in range(5)]
    await asyncio.sleep(0)
    source.release.set()
    histories = await asyncio.gather(*waiting)

    assert len({id(h) for h in histories}) == 1
    assert len(source.round_reads()) == 1


@pytest.mark.asyncio
async def test_the_least_recently_used_players_are_dropped_once_too_many_rounds_are_kept_but_never_the_only_one():
    source = _Source(rounds_each=3)
    alice, bob, carol = (make_user(uuid4()) for _ in range(3))
    cache = _cache(source, rounds=6)

    for user in (alice, bob, alice, carol, alice, bob):
        await cache.load(user)

    assert [user_id for _, user_id in source.round_reads()] == [alice.id, bob.id, carol.id, bob.id]
    alone = _Source(rounds_each=5)
    too_big = _cache(alone, rounds=2)
    assert await too_big.load(alice) is await too_big.load(alice)
    assert len(alone.round_reads()) == 1


@pytest.mark.asyncio
async def test_the_index_is_read_once_per_version_and_comes_from_the_history_when_that_is_kept():
    source, user = _Source(), make_user(uuid4(), handicap=12.0)
    cache = _cache(source)

    before = [await cache.handicap_index(user), await cache.handicap_index(user)]
    source.version = 1
    after = await cache.handicap_index(user)
    source.version = 2
    await cache.load(user)
    from_history = await cache.handicap_index(user)

    assert [*before, after, from_history] == [12.0] * 4
    assert [kind for kind, _ in source.calls if kind != "version"] == ["latest", "latest", "rounds"]


@pytest.mark.asyncio
async def test_a_history_works_each_answer_out_once():
    history, worked = PlayerHistory(None, []), []

    async def slow():
        return worked.append("slow") or "slow answer"

    answers = [await history.answer(q, work) for q, work in [("a", lambda: worked.append("a") or "a")] * 2 + [("slow", slow)] * 2]

    assert (answers, worked) == (["a", "a", "slow answer", "slow answer"], ["a", "slow"])


@pytest.mark.asyncio
async def test_a_history_keeps_only_its_most_recent_answers():
    history = PlayerHistory(None, [])
    for n in range(ANSWERS_KEPT + 1):
        await history.answer(n, lambda n=n: n)

    worked = []
    await history.answer(0, lambda: worked.append(0) or 0)
    await history.answer(ANSWERS_KEPT, lambda: worked.append(ANSWERS_KEPT))

    assert worked == [0]


@pytest.mark.asyncio
async def test_an_answer_asked_for_while_it_is_being_worked_out_waits_for_that_work():
    history, worked, release = PlayerHistory(None, []), [], asyncio.Event()

    async def slow():
        worked.append("slow")
        await release.wait()
        return "slow answer"

    asked = [asyncio.ensure_future(history.answer(("slow",), slow)) for _ in range(2)]
    await asyncio.sleep(0)
    release.set()

    assert await asyncio.gather(*asked) == ["slow answer", "slow answer"]
    assert worked == ["slow"]
