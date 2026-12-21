import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from analytics.history_cache import HistoryCache
from api.dependencies import get_current_user, get_db, get_histories
from api.messages import ROUND_NOT_FOUND
from api.pagination import PageCursor
from api import stats_answers
from api.round_responses import round_detail
from api.round_schemas import RoundPage, RoundResponse
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("", response_model=RoundPage)
async def list_my_rounds(
    page: PageCursor = Depends(),
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    summaries = await stats_answers.round_summaries(db, await histories.load(user), user)
    fetched = summaries[page.offset : page.offset + page.limit + 1]
    return page.page(fetched, fetched[: page.limit])


@router.get("/{round_id}", response_model=RoundResponse)
async def get_my_round(
    round_id: UUID,
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    round_, history = await asyncio.gather(
        db.rounds.get_round(str(round_id), user_id=str(user.id)),
        histories.load(user),
    )
    if round_ is None:
        raise HTTPException(404, ROUND_NOT_FOUND)
    return round_detail(round_, history.handicap_index)
