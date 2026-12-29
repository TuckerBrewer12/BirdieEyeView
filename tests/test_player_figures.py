import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from analytics.player_figures import FigureCache, PlayerFigures
from analytics.player_history import PlayerHistory
from tests.analytics_builders import course, par_round
from tests.helpers import make_user

RATED = course(rating=72.0, slope=113)
NINE = course(9)
FIRST_DAY = datetime(2026, 1, 1, tzinfo=timezone.utc)


class _Source:
    def __init__(self, rounds_by_user):
        self.rounds_by_user = rounds_by_user
        self.batches = []
        self.release = None

    async def get_round_counts(self, user_ids):
        return {i: len(self.rounds_by_user[i]) for i in user_ids if self.rounds_by_user.get(i)}

    async def get_rounds_for_users(self, user_ids):
        self.batches.append(list(user_ids))
        if self.release is not None:
            await self.release.wait()
        return {i: self.rounds_by_user[i] for i in user_ids if self.rounds_by_user.get(i)}


def _newest_first(count, **kwargs):
    return [par_round(over=n % 13, course_obj=RATED, tee_box="Blue", date=FIRST_DAY + timedelta(days=n), round_id=str(n), **kwargs)
            for n in reversed(range(count))]


def _players(count):
    return [(make_user(uuid4()), 1) for _ in range(count)]


def _source(players, rounds_each=3):
    return _Source({user.id: _newest_first(rounds_each) for user, _ in players})


@pytest.mark.asyncio
async def test_figures_match_each_players_own_history_for_every_kind_of_account():
    undated = par_round(over=1, course_obj=RATED, date=None)
    nine = par_round(range(1, 10), course_obj=NINE, date=FIRST_DAY + timedelta(days=90))
    accounts = [
        (make_user(uuid4()), _newest_first(40)),
        (make_user(uuid4()), []),
        (make_user(uuid4()), [undated]),
        (make_user(uuid4()), [*_newest_first(25), undated]),
        (make_user(uuid4()), [nine, *_newest_first(4)]),
        (make_user(uuid4(), handicap=9.4), []),
        (make_user(uuid4(), handicap=5.0), _newest_first(30)),
        (make_user(uuid4(), handicap=5.0, last_handicap_update=FIRST_DAY + timedelta(days=12)), _newest_first(30)),
    ]
    source = _Source({user.id: rounds for user, rounds in accounts})

    figures = await FigureCache(source).load([(user, None) for user, _ in accounts])

    assert figures == {
        user.id: PlayerFigures(
            PlayerHistory(user, rounds).handicap_index,
            rounds[0].date.date() if rounds and rounds[0].date else None,
        )
        for user, rounds in accounts
    }
    assert figures[accounts[0][0].id].last_played == date(2026, 2, 9)


@pytest.mark.asyncio
async def test_only_a_player_whose_version_moved_is_read_again():
    players = _players(3)
    source = _source(players)
    cache = FigureCache(source)
    before = await cache.load(players)
    changed = players[1][0]
    source.rounds_by_user[changed.id] = _newest_first(9)

    assert await cache.load(players) == before
    after = await cache.load([players[0], (changed, 2), players[2]])

    assert source.batches == [[user.id for user, _ in players], [changed.id]]
    assert after[changed.id].last_played == date(2026, 1, 9)
    assert {**after, changed.id: before[changed.id]} == before


@pytest.mark.asyncio
async def test_a_long_list_is_read_in_batches_of_bounded_rounds():
    players = _players(5)
    source = _source(players, rounds_each=3)
    source.rounds_by_user[players[3][0].id] = _newest_first(20)

    await FigureCache(source, rounds_per_batch=6).load(players)

    assert [len(batch) for batch in source.batches] == [2, 1, 1, 1]


@pytest.mark.asyncio
async def test_lists_opened_together_read_a_shared_friend_once():
    players = _players(4)
    source = _source(players)
    source.release = asyncio.Event()
    cache = FigureCache(source, rounds_per_batch=6)

    opened = [asyncio.create_task(cache.load(players)) for _ in range(3)]
    await asyncio.sleep(0)
    source.release.set()
    lists = await asyncio.gather(*opened)

    assert lists[0] == lists[1] == lists[2]
    assert len(lists[0]) == 4
    assert len(source.batches) == 2


@pytest.mark.asyncio
async def test_figures_kept_are_bounded_and_a_longer_list_is_still_complete():
    players = _players(5)
    source = _source(players)
    cache = FigureCache(source, players=2, rounds_per_batch=3)

    assert len(await cache.load(players)) == 5
    source.batches.clear()
    await cache.load(players[3:])
    assert source.batches == []
    await cache.load(players[:1])
    assert source.batches == [[players[0][0].id]]
