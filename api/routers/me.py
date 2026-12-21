from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_current_user, get_db
from api.request_models import CreateUserTeeRequest, PatchUserTeeRequest, UpdateUserRequest
from api.routers import users
from api.stats_answers import warm_stats_afterwards
from api.user_schemas import UserResponse, UserTeePage, UserTeeResponse
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("", response_model=UserResponse)
async def get_me(db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)):
    return await users.get_user(db=db, user=me)


@router.patch("", response_model=UserResponse, dependencies=[Depends(warm_stats_afterwards)])
async def update_me(
    patch: UpdateUserRequest, db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)
):
    return await users.update_user(req=patch, db=db, user=me)


@router.get("/tees", response_model=UserTeePage)
async def list_my_tees(
    course_id: Optional[UUID] = Query(None),
    db: DatabaseManager = Depends(get_db),
    me: User = Depends(get_current_user),
):
    tees = await users.get_user_tees(course_id=course_id, db=db, user=me)
    return UserTeePage(items=[UserTeeResponse.model_validate(tee) for tee in tees])


@router.post(
    "/tees", response_model=UserTeeResponse, status_code=201, dependencies=[Depends(warm_stats_afterwards)]
)
async def create_my_tee(
    tee: CreateUserTeeRequest, db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)
):
    return await users.create_user_tee(req=tee, db=db, user=me)


@router.patch("/tees/{tee_id}", response_model=UserTeeResponse, dependencies=[Depends(warm_stats_afterwards)])
async def update_my_tee(
    tee_id: UUID,
    patch: PatchUserTeeRequest,
    db: DatabaseManager = Depends(get_db),
    me: User = Depends(get_current_user),
):
    merge = patch.merged_yardages if patch.hole_yardages is not None else None
    return await users.save_tee_changes(db, me, tee_id, patch.changes(), merge)


@router.delete("/tees/{tee_id}", status_code=204, dependencies=[Depends(warm_stats_afterwards)])
async def delete_my_tee(tee_id: UUID, db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)):
    await users.delete_user_tee(tee_id=tee_id, db=db, user=me)
