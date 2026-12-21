import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from analytics.history_cache import HistoryCache
from api.dependencies import get_current_user, get_db, get_histories
from api.messages import ROUND_NOT_FOUND
from api.pagination import PageCursor
from api.round_responses import round_detail, round_list
from api.round_schemas import RoundPage, RoundResponse
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("", response_model=RoundPage)
async def list_my_rounds(
    page: PageCursor = Depends(),
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
):
    fetched = await db.rounds.get_round_summaries_for_user(str(user.id), limit=page.limit + 1, offset=page.offset)
    return page.page(fetched, round_list(fetched[: page.limit]))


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
