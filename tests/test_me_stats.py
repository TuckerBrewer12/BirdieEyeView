from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from api.main import create_app
from api.routers import me_stats
from tests.analytics_builders import par_round
from tests.helpers import histories_of, make_mock_database, make_user


def rounds_db(*rounds):
    db = make_mock_database()
    db.rounds.get_rounds_for_user = AsyncMock(return_value=list(rounds))
    db.rounds.get_round_summaries_for_user = AsyncMock(return_value=list(rounds))
    return db


def test_stats_routes_live_under_me_with_function_name_operation_ids():
    paths = create_app().openapi()["paths"]

    assert {
        path: paths[path]["get"]["operationId"]
        for path in paths
        if path.startswith("/api/v1/me/")
    } == {
        "/api/v1/me/stats/overview": "stats_overview",
        "/api/v1/me/goal": "goal",
        "/api/v1/me/benchmark": "benchmark",
        "/api/v1/me/rounds/{round_id}/comparison": "round_comparison",
    }


@pytest.mark.asyncio
async def test_stats_overview_reads_the_signed_in_golfers_rounds():
    user = make_user(uuid4())
    db = rounds_db(par_round(over=8, round_id="r1"))

    overview = await me_stats.stats_overview(user=user, db=db, histories=histories_of(db))

    assert (overview.total_rounds, overview.best_round) == (1, 80)
    assert db.rounds.get_round_summaries_for_user.await_args.args[0] == str(user.id)


@pytest.mark.asyncio
async def test_goal_without_a_scoring_goal_is_a_400():
    with pytest.raises(HTTPException) as missing:
        await me_stats.goal(limit=20, user=make_user(uuid4()), histories=histories_of(make_mock_database()))

    assert missing.value.status_code == 400


@pytest.mark.asyncio
async def test_benchmark_against_a_stranger_is_forbidden():
    db = rounds_db()
    db.friendships.are_friends = AsyncMock(return_value=False)

    with pytest.raises(HTTPException) as refused:
        await me_stats.benchmark(
            against="friend", handicap=None, friend_id=uuid4(), limit=20,
            user=make_user(uuid4()), db=db, histories=histories_of(db),
        )

    assert refused.value.status_code == 403


@pytest.mark.asyncio
async def test_comparison_of_a_round_outside_the_history_is_a_404():
    db = rounds_db(par_round(round_id=str(uuid4())))

    with pytest.raises(HTTPException) as missing:
        await me_stats.round_comparison(round_id=uuid4(), user=make_user(uuid4()), histories=histories_of(db))

    assert missing.value.status_code == 404
