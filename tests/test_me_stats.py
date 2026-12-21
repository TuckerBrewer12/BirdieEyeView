from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from api.main import create_app
from api.routers import me_stats, stats
from api.stats_filters import stats_filters
from api.analytics_schemas import AnalyticsKpis, AnalyticsResponse
from api.stats_sections import HandicapStats, ScoringStats, ShortGameStats
from tests.analytics_builders import course, par_round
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
        "/api/v1/me/stats/scoring": "stats_scoring",
        "/api/v1/me/stats/short-game": "stats_short_game",
        "/api/v1/me/handicap": "handicap",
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


@pytest.mark.asyncio
async def test_scoring_matches_the_analytics_reply_without_raw_scores():
    user = make_user(uuid4())
    blue = course(rating=72.0, slope=130, yardage=380)
    played = [par_round(over=over, round_id=f"r{over}", course_obj=blue, tee_box="Blue") for over in (3, 8, 12)]
    db = rounds_db(*reversed(played))
    db.users.get_user = AsyncMock(return_value=user)
    histories = histories_of(db)

    scoring = (await me_stats.stats_scoring(stats_filters(50, None, None), user, histories)).model_dump()
    full = (await stats.get_analytics(user.id, 50, None, None, db, user, histories)).model_dump()

    assert scoring["scoring_average"] == full["kpis"]["scoring_average"]
    assert scoring["score_trend"] == full["score_trend"]
    assert scoring["scoring_by_yardage"]
    assert all("raw_scores" not in row for row in scoring["scoring_by_yardage"])
    assert all(row["raw_scores"] for row in full["scoring_by_yardage"])


def test_stats_filters_read_home_all_and_course_ids():
    course_id = str(uuid4())

    assert stats_filters(20, None, "home").course_id == "home"
    assert stats_filters(20, None, "all").course_id is None
    assert stats_filters(20, "ytd", course_id).course_id == course_id
    assert stats_filters(20, "ytd", None).since.month == 1
    with pytest.raises(HTTPException) as bad:
        stats_filters(20, None, "not-a-course")
    assert bad.value.status_code == 422


def test_the_three_sections_carry_every_analytics_figure_once():
    figures = (set(AnalyticsKpis.model_fields) | set(AnalyticsResponse.model_fields)) - {"kpis"}
    sections = [set(model.model_fields) for model in (ScoringStats, ShortGameStats, HandicapStats)]

    assert set().union(*sections) == figures
    assert sections[0] & sections[1] == {"total_rounds"}
    assert not sections[2] & (sections[0] | sections[1])


@pytest.mark.asyncio
async def test_short_game_and_handicap_use_the_same_filters_as_scoring():
    user = make_user(uuid4())
    played = [par_round(over=over, round_id=f"r{over}") for over in (3, 8, 12)]
    db = rounds_db(*reversed(played))
    histories = histories_of(db)

    short_game = await me_stats.stats_short_game(stats_filters(2, None, None), user, histories)
    handicap = await me_stats.handicap(stats_filters(2, None, None), user, histories)

    assert short_game.total_rounds == 2
    assert [row.round_id for row in short_game.putts_trend] == ["r8", "r12"]
    assert len(handicap.handicap_trend) == 2
