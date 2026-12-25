import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest

from analytics.answer_cache import BYTES_AROUND_EACH_ANSWER, AnswerCache
from analytics.history_cache import HistoryCache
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
async def test_a_kept_answer_outlives_the_rounds_it_came_from_until_something_changes():
    source, days = _Source(rounds_each=3), [DAY]
    alice, bob = make_user(uuid4()), make_user(uuid4())
    cache = _cache(source, today=lambda: days[-1], rounds=2)
    question = ("count",)

    async def ask(user):
        player = await cache.player(user)
        kept = player.kept(question)
        if kept is None:
            await player.work_out(question, lambda history: {"rounds": len(history.rounds)})
        return kept

    first = [await ask(user) for user in (alice, bob)]
    again = [await ask(user) for user in (alice, bob, alice, bob)]
    reads = len(source.round_reads())
    source.version = 1
    after_a_write, warm = await ask(alice), await ask(alice)
    days.append(DAY + timedelta(days=1))
    after_midnight = await ask(alice)
    with_goal = await ask(alice.model_copy(update={"scoring_goal": 80}))

    assert first == [None, None]
    assert again == [b'{"rounds":3}'] * 4
    assert reads == 2
    assert warm == b'{"rounds":3}'
    assert (after_a_write, after_midnight, with_goal) == (None, None, None)


@pytest.mark.asyncio
async def test_an_answer_asked_for_while_it_is_being_worked_out_waits_for_that_work():
    source, user = _Source(), make_user(uuid4())
    source.release = asyncio.Event()
    cache, worked = _cache(source), []

    async def slow(_):
        worked.append("slow")
        await asyncio.sleep(0)
        return "slow answer"

    players = [await cache.player(user) for _ in range(2)]
    asked = [asyncio.ensure_future(player.work_out(("slow",), slow)) for player in players]
    await asyncio.sleep(0)
    source.release.set()

    assert await asyncio.gather(*asked) == ["slow answer", "slow answer"]
    assert (worked, len(source.round_reads()), cache.working) == (["slow"], 1, {})


@pytest.mark.asyncio
async def test_a_question_that_fails_is_asked_again():
    cache, user = _cache(_Source()), make_user(uuid4())
    player = await cache.player(user)

    def fail(_):
        raise LookupError

    with pytest.raises(LookupError):
        await player.work_out(("q",), fail)

    assert player.kept(("q",)) is None
    assert await player.work_out(("q",), lambda _: "found") == "found"


def test_the_least_recently_asked_answers_are_dropped_to_stay_within_the_bytes_allowed():
    cache = AnswerCache(3 * (BYTES_AROUND_EACH_ANSWER + 100))
    for player in ("alice", "bob", "carol"):
        cache.keep(player, "q", 1, player)
    cache.get("alice", "q", 1)
    cache.keep("alice", "q", 2, "newer")
    cache.get("alice", "q", 2)
    cache.keep("dave", "q", 1, "dave")

    assert [cache.get(player, "q", 1) for player in ("alice", "bob", "carol", "dave")] == [None, None, b'"carol"', b'"dave"']
    assert cache.get("alice", "q", 2) == b'"newer"'

    cache.keep("erin", "q", 1, [n * 7919 for n in range(20_000)])

    assert cache.get("erin", "q", 1) is None
