import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from analytics.history_cache import HistoryCache
from api.dependencies import get_current_user, get_db, get_histories
from api.messages import ROUND_NOT_FOUND
from api.pagination import PageCursor
from api import stats_answers
from api.idempotency import IdempotentCreate, idempotent_create
from api.request_models import CreateRoundRequest, LinkCourseRequest, PatchRoundRequest
from api.round_responses import round_detail
from api.round_schemas import RoundPage, RoundResponse
from api.routers.rounds import apply_round_edits, link_round_to_course
from api.routers.scan import save_typed_round
from api.stats_answers import warm_stats_afterwards
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("", response_model=RoundPage)
async def list_my_rounds(
    page: PageCursor = Depends(),
    user: User = Depends(get_current_user),
    histories: HistoryCache = Depends(get_histories),
):
    summaries = await stats_answers.round_summaries(await histories.load(user))
    fetched = summaries[page.offset : page.offset + page.limit + 1]
    return page.page(fetched, fetched[: page.limit])


@router.post("", response_model=RoundResponse, status_code=201, dependencies=[Depends(warm_stats_afterwards)])
async def create_my_round(
    req: CreateRoundRequest,
    create: IdempotentCreate = Depends(idempotent_create),
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    if create.created_id is None:
        create.created_id = str((await save_typed_round(req, db, user, on_created=create.keep)).id)
    round_, history = await asyncio.gather(
        db.rounds.get_round(str(create.created_id), user_id=str(user.id)), histories.load(user)
    )
    if round_ is None:
        raise HTTPException(404, ROUND_NOT_FOUND)
    return await create.reply(201, round_detail(round_, history.handicap_index))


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


@router.patch("/{round_id}", response_model=RoundResponse, dependencies=[Depends(warm_stats_afterwards)])
async def update_my_round(
    round_id: UUID,
    patch: PatchRoundRequest,
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    return await apply_round_edits(round_id, patch, db, user, histories)


@router.delete("/{round_id}", status_code=204, dependencies=[Depends(warm_stats_afterwards)])
async def delete_my_round(
    round_id: UUID,
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
):
    if not await db.rounds.delete_round(str(round_id), user_id=str(user.id)):
        raise HTTPException(404, ROUND_NOT_FOUND)


@router.post(
    "/{round_id}/link-course", response_model=RoundResponse, dependencies=[Depends(warm_stats_afterwards)]
)
async def link_my_round_to_course(
    round_id: UUID,
    req: LinkCourseRequest,
    user: User = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
    histories: HistoryCache = Depends(get_histories),
):
    linked = await link_round_to_course(round_id, req, db, user)
    return round_detail(linked, (await histories.load(user)).handicap_index)
