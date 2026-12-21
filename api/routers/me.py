from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from api.dependencies import get_current_user, get_db
from api.messages import USER_TEE_NOT_FOUND
from api.request_models import CreateUserTeeRequest, PatchUserTeeRequest, UpdateUserRequest
from api.routers import users
from api.user_schemas import UserResponse, UserTeePage, UserTeeResponse
from database.db_manager import DatabaseManager
from models import User

router = APIRouter()


@router.get("", response_model=UserResponse)
async def get_me(db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)):
    return await users.get_user(db=db, user=me)


@router.patch("", response_model=UserResponse)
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


@router.post("/tees", response_model=UserTeeResponse, status_code=201)
async def create_my_tee(
    tee: CreateUserTeeRequest, db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)
):
    return await users.create_user_tee(req=tee, db=db, user=me)


@router.patch("/tees/{tee_id}", response_model=UserTeeResponse)
async def update_my_tee(
    tee_id: UUID,
    patch: PatchUserTeeRequest,
    db: DatabaseManager = Depends(get_db),
    me: User = Depends(get_current_user),
):
    yardages = {}
    if patch.hole_yardages is not None:
        tee = await db.user_tees.get_user_tee(str(tee_id), user_id=str(me.id))
        if tee is None:
            raise HTTPException(404, USER_TEE_NOT_FOUND)
        yardages = tee.hole_yardages
    return await users.update_user_tee(tee_id=tee_id, req=patch.applied_to(yardages), db=db, user=me)


@router.delete("/tees/{tee_id}", status_code=204)
async def delete_my_tee(tee_id: UUID, db: DatabaseManager = Depends(get_db), me: User = Depends(get_current_user)):
    await users.delete_user_tee(tee_id=tee_id, db=db, user=me)
