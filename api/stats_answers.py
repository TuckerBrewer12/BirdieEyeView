import asyncio
import logging
from datetime import date
from typing import List, Optional

from uuid import UUID

from fastapi import BackgroundTasks, Depends, HTTPException

from analytics import benchmarks, round_comparison
from analytics import dashboard as dash
from analytics.goals import goal_report
from analytics.history_cache import HistoryCache
from analytics.player_history import HOME_COURSE, PlayerHistory
from api.analytics_responses import analytics_response
from api.analytics_schemas import AnalyticsResponse
from api.dashboard_responses import dashboard_response
from api.dependencies import get_current_user, get_db, get_histories
from api.goal_responses import goal_report_response
from api.messages import (
    FORBIDDEN, FRIEND_ID_IS_REQUIRED, NO_BENCHMARK_FOR_THAT_HANDICAP, NO_ROUNDS_FOUND, NO_SCORING_GOAL,
    ROUND_NOT_IN_HISTORY,
)
from api.stats_filters import StatsFilters
from api.stats_sections import HandicapStats, ScoringStats, ShortGameStats, section
from api.stats_schemas import (
    BenchmarkComparisonResponse, DashboardResponse, GoalReportResponse, PlayedCourseResponse, RoundComparisonResponse,
)
from database.db_manager import DatabaseManager
from models import User

logger = logging.getLogger(__name__)

PAGE_ANALYTICS_LIMITS = (50, 20, 500)
PAGE_GOAL_LIMIT = 50
WARM_PAUSE_SECONDS = 0.1


async def dashboard(db: DatabaseManager, history: PlayerHistory, user: User) -> DashboardResponse:
    async def work_out() -> DashboardResponse:
        summaries = await db.rounds.get_round_summaries_for_user(str(user.id), limit=None, offset=0)
        return dashboard_response(summaries, history, dash.today())

    return await history.answer(("dashboard",), work_out)


async def analytics(
    history: PlayerHistory, limit: int, course_id: Optional[str] = None, since: Optional[date] = None
) -> AnalyticsResponse:
    return await history.answer(
        ("analytics", limit, course_id, since),
        lambda: analytics_response(history, history.window(limit=limit, course_id=course_id, since=since), dash.today()),
    )


async def scoring(history: PlayerHistory, filters: StatsFilters) -> ScoringStats:
    full = await analytics(history, filters.limit, filters.course_id, filters.since)
    return await history.answer(("scoring", filters), lambda: section(ScoringStats, full))


async def short_game(history: PlayerHistory, filters: StatsFilters) -> ShortGameStats:
    full = await analytics(history, filters.limit, filters.course_id, filters.since)
    return await history.answer(("short-game", filters), lambda: section(ShortGameStats, full))


async def handicap(history: PlayerHistory, filters: StatsFilters) -> HandicapStats:
    full = await analytics(history, filters.limit, filters.course_id, filters.since)
    return await history.answer(("handicap", filters), lambda: section(HandicapStats, full))


def require_goal(user: User) -> None:
    if user.scoring_goal is None and user.scoring_goal_nine is None:
        raise HTTPException(400, NO_SCORING_GOAL)


async def goal(history: PlayerHistory, user: User, limit: int) -> GoalReportResponse:
    def work_out() -> GoalReportResponse:
        rounds = history.window(limit=limit).rounds
        home_course_rounds = history.window(course_id=HOME_COURSE).rounds or None
        report = goal_report(rounds, user.scoring_goal, home_course_rounds, scoring_goal_nine=user.scoring_goal_nine)
        return goal_report_response(report)

    return await history.answer(("goal", limit), work_out)


async def benchmark(
    db: DatabaseManager,
    histories: HistoryCache,
    user: User,
    against: str,
    handicap: Optional[int],
    friend_id: Optional[UUID],
    limit: int,
) -> BenchmarkComparisonResponse:
    history = await histories.load(user)
    rounds = history.window(limit=limit).rounds
    if against == "handicap":
        if handicap is None or benchmarks.handicap_benchmark(handicap) is None:
            raise HTTPException(422, NO_BENCHMARK_FOR_THAT_HANDICAP)
        return await history.answer(
            ("benchmark", handicap, limit),
            lambda: BenchmarkComparisonResponse.model_validate(benchmarks.handicap_comparison(rounds, handicap)),
        )
    if friend_id is None:
        raise HTTPException(422, FRIEND_ID_IS_REQUIRED)
    if not await db.friendships.are_friends(str(user.id), str(friend_id)):
        raise HTTPException(403, FORBIDDEN)
    friend_rounds = (await histories.load(await db.users.get_user(str(friend_id)))).window(limit=limit).rounds
    return BenchmarkComparisonResponse.model_validate(benchmarks.friend_comparison(rounds, friend_rounds))


async def comparison(history: PlayerHistory, round_id: UUID) -> RoundComparisonResponse:
    rounds = history.rounds
    if not rounds:
        raise HTTPException(404, NO_ROUNDS_FOUND)
    round_index = next((i for i, r in enumerate(rounds) if str(r.id) == str(round_id)), None)
    if round_index is None:
        raise HTTPException(404, ROUND_NOT_IN_HISTORY)
    return await history.answer(
        ("comparison", round_index),
        lambda: RoundComparisonResponse.model_validate(round_comparison.round_vs_average(rounds, round_index)),
    )


async def played_courses(db: DatabaseManager, history: PlayerHistory, user: User) -> List[PlayedCourseResponse]:
    async def work_out() -> List[PlayedCourseResponse]:
        courses = await db.rounds.get_played_courses_for_user(str(user.id))
        return [PlayedCourseResponse(**course) for course in courses]

    return await history.answer(("played-courses",), work_out)


async def warm(db: DatabaseManager, histories: HistoryCache, user_id: str) -> None:
    try:
        user = await db.users.get_user(user_id)
        if user is None:
            return
        history = await histories.load(user)
        await dashboard(db, history, user)
        if user.scoring_goal is not None or user.scoring_goal_nine is not None:
            await goal(history, user, PAGE_GOAL_LIMIT)
        for limit in PAGE_ANALYTICS_LIMITS:
            await asyncio.sleep(WARM_PAUSE_SECONDS)
            await analytics(history, limit)
    except Exception:
        logger.warning("Warming stats failed", exc_info=True)


async def warm_signed_in_players(db: DatabaseManager, histories: HistoryCache) -> None:
    try:
        players, rounds = [], 0
        for user_id, count in await db.users.get_signed_in_players():
            if rounds + count > histories.rounds_kept:
                break
            players.insert(0, user_id)
            rounds += count
    except Exception:
        logger.warning("Listing signed-in players to warm failed", exc_info=True)
        return
    for user_id in players:
        await warm(db, histories, user_id)
        await asyncio.sleep(WARM_PAUSE_SECONDS)


def warm_stats_afterwards(
    background: BackgroundTasks,
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
    current_user: User = Depends(get_current_user),
) -> None:
    background.add_task(warm, db, histories, str(current_user.id))
