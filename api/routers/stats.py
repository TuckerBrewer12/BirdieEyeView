from typing import List, Literal, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from database.db_manager import DatabaseManager
from api.messages import (
    COURSE_ID_MUST_BE_A_VALID_UUID, FORBIDDEN, FRIEND_ID_IS_REQUIRED, NO_BENCHMARK_FOR_THAT_HANDICAP, NO_ROUNDS_FOUND,
    NO_SCORING_GOAL, ROUND_NOT_IN_HISTORY, USER_NOT_FOUND,
)
from api.dependencies import get_current_user, get_db, get_histories, get_self
from api.input_validation import ensure_uuid_str
from models import User
from api.course_analytics_responses import course_analytics
from api.analytics_responses import analytics_response
from api.dashboard_responses import dashboard_response
from api.goal_responses import goal_report_response
from api.analytics_schemas import AnalyticsResponse
from api.stats_schemas import (
    BenchmarkComparisonResponse,
    CourseAnalyticsResponse,
    DashboardResponse,
    GoalReportResponse,
    PlayedCourseResponse,
    RoundComparisonResponse,
)
from analytics import benchmarks
from analytics import dashboard
from analytics import round_comparison
from analytics.goals import goal_report
from analytics.history_cache import HistoryCache
from analytics.player_history import HOME_COURSE, PlayerHistory, timeframe_start

router = APIRouter()

MAX_ANALYTICS_ROUNDS = 500


@router.get("/dashboard/{user_id}", response_model=DashboardResponse)
async def get_dashboard(
    user: User = Depends(get_self),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    history = await histories.load(user)
    return await history.answer(("dashboard",), lambda: _dashboard(db, user, history))


async def _dashboard(db: DatabaseManager, user: User, history: PlayerHistory):
    summaries = await db.rounds.get_round_summaries_for_user(str(user.id), limit=None, offset=0)
    return dashboard_response(summaries, history, dashboard.today())


@router.get("/analytics/{user_id}", response_model=AnalyticsResponse)
async def get_analytics(
    user_id: UUID,
    limit: int = Query(default=50, ge=1, le=MAX_ANALYTICS_ROUNDS),
    course_id: Optional[str] = Query(default=None),
    timeframe: Optional[Literal["ytd", "1y"]] = Query(default=None),
    db: DatabaseManager = Depends(get_db),
    current_user: User = Depends(get_current_user),
    histories: HistoryCache = Depends(get_histories),
):
    viewer_id = str(current_user.id)
    target_user_id = str(user_id)
    can_view = viewer_id == target_user_id or await db.friendships.are_friends(viewer_id, target_user_id)
    if not can_view:
        raise HTTPException(403, FORBIDDEN)
    user = await db.users.get_user(target_user_id)
    if not user:
        raise HTTPException(404, USER_NOT_FOUND)

    window_course_id: Optional[str] = None
    if course_id == HOME_COURSE:
        window_course_id = HOME_COURSE
    elif course_id and course_id != "all":
        try:
            window_course_id = ensure_uuid_str(course_id, "course_id")
        except ValueError:
            raise HTTPException(422, COURSE_ID_MUST_BE_A_VALID_UUID) from None

    today = dashboard.today()
    since = timeframe_start(timeframe, today)
    history = await histories.load(user)
    return await history.answer(
        ("analytics", limit, window_course_id, since),
        lambda: analytics_response(
            history, history.window(limit=limit, course_id=window_course_id, since=since), today
        ),
    )


@router.get("/{user_id}/played-courses", response_model=List[PlayedCourseResponse])
async def get_played_courses(
    user: User = Depends(get_self),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    history = await histories.load(user)
    return await history.answer(("played-courses",), lambda: _played_courses(db, user))


async def _played_courses(db: DatabaseManager, user: User) -> List[PlayedCourseResponse]:
    courses = await db.rounds.get_played_courses_for_user(str(user.id))
    return [PlayedCourseResponse(**course) for course in courses]


@router.get("/{user_id}/goal-report", response_model=GoalReportResponse)
async def get_goal_report(
    limit: int = Query(default=50, ge=1, le=MAX_ANALYTICS_ROUNDS),
    user: User = Depends(get_self),
    histories: HistoryCache = Depends(get_histories),
):
    if user.scoring_goal is None and user.scoring_goal_nine is None:
        raise HTTPException(400, NO_SCORING_GOAL)

    history = await histories.load(user)
    return await history.answer(("goal", limit), lambda: _goal_report(history, user, limit))


def _goal_report(history: PlayerHistory, user: User, limit: int) -> GoalReportResponse:
    rounds = history.window(limit=limit).rounds
    home_course_rounds = history.window(course_id=HOME_COURSE).rounds or None
    report = goal_report(rounds, user.scoring_goal, home_course_rounds, scoring_goal_nine=user.scoring_goal_nine)
    return goal_report_response(report)


@router.get("/{user_id}/benchmark", response_model=BenchmarkComparisonResponse)
async def get_benchmark_comparison(
    against: Literal["handicap", "friend"],
    handicap: Optional[int] = Query(default=None),
    friend_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=MAX_ANALYTICS_ROUNDS),
    user: User = Depends(get_self),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    viewer_id = str(user.id)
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
    if not await db.friendships.are_friends(viewer_id, str(friend_id)):
        raise HTTPException(403, FORBIDDEN)
    friend_rounds = (await histories.load(await db.users.get_user(str(friend_id)))).window(limit=limit).rounds
    return BenchmarkComparisonResponse.model_validate(benchmarks.friend_comparison(rounds, friend_rounds))


@router.get("/compare/{user_id}/{round_id}", response_model=RoundComparisonResponse)
async def get_round_comparison(
    round_id: UUID,
    user: User = Depends(get_self),
    histories: HistoryCache = Depends(get_histories),
):
    history = await histories.load(user)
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


@router.get("/course-analytics/{user_id}/{course_id}", response_model=CourseAnalyticsResponse)
async def get_course_analytics(
    course_id: UUID,
    user: User = Depends(get_self),
    histories: HistoryCache = Depends(get_histories),
):
    history = await histories.load(user)
    return await history.answer(
        ("course", str(course_id)), lambda: course_analytics(str(course_id), history.window(course_id=str(course_id)))
    )
