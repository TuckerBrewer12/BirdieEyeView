import asyncio
import logging
from datetime import date
from typing import List, Optional

from fastapi import BackgroundTasks, Depends

from analytics import dashboard as dash
from analytics.goals import goal_report
from analytics.history_cache import HistoryCache
from analytics.player_history import HOME_COURSE, PlayerHistory
from api.analytics_responses import analytics_response
from api.analytics_schemas import AnalyticsResponse
from api.dashboard_responses import dashboard_response
from api.dependencies import get_current_user, get_db, get_histories
from api.goal_responses import goal_report_response
from api.round_responses import round_list
from api.round_schemas import RoundSummaryResponse
from api.stats_schemas import DashboardResponse, GoalReportResponse, PlayedCourseResponse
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


async def round_summaries(db: DatabaseManager, history: PlayerHistory, user: User) -> List[RoundSummaryResponse]:
    async def work_out() -> List[RoundSummaryResponse]:
        return round_list(await db.rounds.get_round_summaries_for_user(str(user.id), limit=None, offset=0))

    return await history.answer(("round-summaries",), work_out)


async def analytics(
    history: PlayerHistory, limit: int, course_id: Optional[str] = None, since: Optional[date] = None
) -> AnalyticsResponse:
    return await history.answer(
        ("analytics", limit, course_id, since),
        lambda: analytics_response(history, history.window(limit=limit, course_id=course_id, since=since), dash.today()),
    )


async def goal(history: PlayerHistory, user: User, limit: int) -> GoalReportResponse:
    def work_out() -> GoalReportResponse:
        rounds = history.window(limit=limit).rounds
        home_course_rounds = history.window(course_id=HOME_COURSE).rounds or None
        report = goal_report(rounds, user.scoring_goal, home_course_rounds, scoring_goal_nine=user.scoring_goal_nine)
        return goal_report_response(report)

    return await history.answer(("goal", limit), work_out)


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
