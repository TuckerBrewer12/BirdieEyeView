from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api.routers import users
from database.exceptions import ConflictError
from models import UserTee
from tests.helpers import make_mock_database, make_user


def test_create_user_tee_request_normalizes_hole_numbers():
    request = users.CreateUserTeeRequest(name="Blue", hole_yardages={"1": 400})

    assert request.hole_yardages == {1: 400}


def test_friend_request_normalizes_code():
    request = users.SendFriendRequest(addressee_friend_code=" ab-12 ")

    assert request.addressee_friend_code == "AB-12"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"addressee_user_id": uuid4(), "addressee_friend_code": "ABCD"},
    ],
)
def test_friend_request_rejects_invalid_recipient(payload):
    with pytest.raises(ValidationError):
        users.SendFriendRequest(**payload)


def test_create_user_tee_request_rejects_invalid_hole_number():
    with pytest.raises(ValidationError):
        users.CreateUserTeeRequest(name="Blue", hole_yardages={"bad": 400})


@pytest.fixture
def tee_database():
    user_id = uuid4()
    tee_id = uuid4()
    user = make_user(user_id)
    user_tee = UserTee(id=str(tee_id), user_id=str(user_id), name="Blue")
    db = make_mock_database()
    db.user_tees.get_user_tees = AsyncMock(return_value=[user_tee])
    db.user_tees.create_user_tee = AsyncMock(return_value=user_tee)
    db.user_tees.update_user_tee = AsyncMock(return_value=user_tee)
    db.user_tees.delete_user_tee = AsyncMock(return_value=True)
    return user_id, tee_id, user, user_tee, db


@pytest.mark.asyncio
async def test_delete_referenced_user_tee_returns_clear_conflict(tee_database):
    _, tee_id, user, _, db = tee_database
    db.user_tees.delete_user_tee.side_effect = ConflictError('Used by past rounds')
    with pytest.raises(HTTPException) as raised:
        await users.delete_user_tee(tee_id, db, user)
    assert raised.value.status_code == 409
    assert 'past rounds' in raised.value.detail


@pytest.mark.parametrize(("field", "value"), [("scoring_goal", 18), ("scoring_goal", 270), ("scoring_goal_nine", 9), ("scoring_goal_nine", 135)])
def test_update_user_request_accepts_domain_goal_bounds(field, value):
    assert getattr(users.UpdateUserRequest(**{field: value}), field) == value


@pytest.mark.parametrize(("field", "value"), [("scoring_goal", 17), ("scoring_goal", 271), ("scoring_goal_nine", 8), ("scoring_goal_nine", 136)])
def test_update_user_request_rejects_goals_outside_domain_bounds(field, value):
    with pytest.raises(ValidationError):
        users.UpdateUserRequest(**{field: value})


def test_user_tee_request_omits_unknown_yardages():
    assert users.CreateUserTeeRequest(name="Blue", hole_yardages={"1": 400, "2": None}).hole_yardages == {1: 400}


@pytest.mark.parametrize("yardages", [{"1": [400]}, {"1": 350.9}, {"01": 350, "1": 400}])
def test_user_tee_request_rejects_malformed_yardages(yardages):
    with pytest.raises(ValidationError):
        users.CreateUserTeeRequest(name="Blue", hole_yardages=yardages)
