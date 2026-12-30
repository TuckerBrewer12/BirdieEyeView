import asyncio
import inspect
import logging
from datetime import date
from functools import cache
from typing import Any, Callable, Hashable, List, Optional

from fastapi import BackgroundTasks, Depends, Response
from pydantic import TypeAdapter

from analytics import dashboard as dash
from analytics.goals import goal_report
from analytics.history_cache import HistoryCache, PlayerAnswers
from analytics.player_history import HOME_COURSE, PlayerHistory
from api.analytics_responses import analytics_response
from api.analytics_schemas import AnalyticsResponse
from api.dashboard_responses import dashboard_response
from api.dependencies import get_current_user, get_db, get_histories
from api.goal_responses import goal_report_response
from api.stats_schemas import DashboardResponse, GoalReportResponse, PlayedCourseResponse
from database.db_manager import DatabaseManager
from models import User

logger = logging.getLogger(__name__)

PAGE_ANALYTICS_LIMITS = (50, 20, 500)
PAGE_GOAL_LIMIT = 50
WARM_PAUSE_SECONDS = 0.1
WARM_TURN_SECONDS = 30

response_type = cache(TypeAdapter)


async def answer(
    player: PlayerAnswers, question: Hashable, response_model: Any, work_out: Callable[[PlayerHistory], Any]
) -> Response:
    async def page(history: PlayerHistory) -> bytes:
        answer = work_out(history)
        if inspect.isawaitable(answer):
            answer = await answer
        sent_as = response_type(response_model)
        return sent_as.dump_json(sent_as.validate_python(answer, from_attributes=True), by_alias=True)

    return Response(await player.answer(question, page), media_type="application/json")


async def dashboard(db: DatabaseManager, player: PlayerAnswers, user: User) -> Response:
    async def work_out(history: PlayerHistory) -> DashboardResponse:
        summaries = await db.rounds.get_round_summaries_for_user(str(user.id), limit=None, offset=0)
        return dashboard_response(summaries, history, dash.today())

    return await answer(player, ("dashboard",), DashboardResponse, work_out)


async def analytics(
    player: PlayerAnswers, limit: int, course_id: Optional[str] = None, since: Optional[date] = None
) -> Response:
    def work_out(history: PlayerHistory) -> AnalyticsResponse:
        return analytics_response(
            history, history.window(limit=limit, course_id=course_id, since=since), dash.today()
        )

    return await answer(player, ("analytics", limit, course_id, since), AnalyticsResponse, work_out)


async def goal(player: PlayerAnswers, user: User, limit: int) -> Response:
    def work_out(history: PlayerHistory) -> GoalReportResponse:
        rounds = history.window(limit=limit).rounds
        home_course_rounds = history.window(course_id=HOME_COURSE).rounds or None
        report = goal_report(rounds, user.scoring_goal, home_course_rounds, scoring_goal_nine=user.scoring_goal_nine)
        return goal_report_response(report)

    return await answer(player, ("goal", limit), GoalReportResponse, work_out)


async def played_courses(db: DatabaseManager, player: PlayerAnswers, user: User) -> Response:
    return await answer(
        player,
        ("played-courses",),
        List[PlayedCourseResponse],
        lambda _: db.rounds.get_played_courses_for_user(str(user.id)),
    )


async def warm(db: DatabaseManager, histories: HistoryCache, user_id: str) -> None:
    async with histories.warming:
        turn = asyncio.ensure_future(_warm(db, histories, user_id))
        try:
            await asyncio.wait([turn], timeout=WARM_TURN_SECONDS)
        except asyncio.CancelledError:
            turn.cancel()
            raise


async def _warm(db: DatabaseManager, histories: HistoryCache, user_id: str) -> None:
    try:
        user = await db.users.get_user(user_id)
        if user is None:
            return
        player = await histories.player(user)
        await dashboard(db, player, user)
        if user.scoring_goal is not None or user.scoring_goal_nine is not None:
            await goal(player, user, PAGE_GOAL_LIMIT)
        for limit in PAGE_ANALYTICS_LIMITS:
            await asyncio.sleep(WARM_PAUSE_SECONDS)
            await analytics(player, limit)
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
