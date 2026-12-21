from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from analytics.history_cache import HistoryCache
from api import stats_answers as answers
from api.dependencies import get_current_user, get_db, get_histories
from api.stats_schemas import (
    BenchmarkComparisonResponse,
    DashboardResponse,
    GoalReportResponse,
    RoundComparisonResponse,
)
from database.db_manager import DatabaseManager
from models import User

router = APIRouter(prefix="/me")

MAX_ROUNDS = 500


@router.get("/stats/overview", response_model=DashboardResponse)
async def stats_overview(
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    return await answers.dashboard(db, await histories.load(user), user)


@router.get("/goal", response_model=GoalReportResponse)
async def goal(
    limit: int = Query(default=20, ge=1, le=MAX_ROUNDS),
    user: User = Depends(get_current_user),
    histories: HistoryCache = Depends(get_histories),
):
    answers.require_goal(user)
    return await answers.goal(await histories.load(user), user, limit)


@router.get("/benchmark", response_model=BenchmarkComparisonResponse)
async def benchmark(
    against: Literal["handicap", "friend"],
    handicap: Optional[int] = Query(default=None),
    friend_id: Optional[UUID] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=MAX_ROUNDS),
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    return await answers.benchmark(db, histories, user, against, handicap, friend_id, limit)


@router.get("/rounds/{round_id}/comparison", response_model=RoundComparisonResponse)
async def round_comparison(
    round_id: UUID,
    user: User = Depends(get_current_user),
    histories: HistoryCache = Depends(get_histories),
):
    return await answers.comparison(await histories.load(user), round_id)
