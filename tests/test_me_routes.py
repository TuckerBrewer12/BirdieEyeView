from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Mapping
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.dependencies import get_current_user, get_db, get_histories
from api.routers import me
from models import UserTee
from tests.helpers import make_mock_database, make_user


@pytest.fixture
def api():
    caller = make_user(uuid4())
    db = make_mock_database()
    db.users.get_user = AsyncMock(return_value=caller)
    db.users.update_user = AsyncMock(return_value=caller)
    app = FastAPI()
    app.include_router(me.router, prefix="/api/v1/me")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: caller
    return TestClient(app, raise_server_exceptions=False), db, caller


def _tee(caller, **fields):
    return UserTee(**{"id": str(uuid4()), "user_id": str(caller.id), "name": "Blue", **fields})


def _kwargs(mock: AsyncMock) -> Mapping[str, Any]:
    assert mock.await_args is not None
    return mock.await_args.kwargs


def test_me_reads_the_signed_in_golfer(api):
    client, db, caller = api

    response = client.get("/api/v1/me")

    assert response.status_code == 200
    assert response.json()["id"] == str(caller.id)
    db.users.get_user.assert_awaited_once_with(str(caller.id))


def test_patching_me_clears_a_null_and_leaves_omitted_fields_alone(api):
    client, db, caller = api

    response = client.patch("/api/v1/me", json={"home_course_id": None, "scoring_goal": 85})

    assert response.status_code == 200
    db.users.update_user.assert_awaited_once_with(str(caller.id), home_course_id=None, scoring_goal=85)


def test_my_tees_come_back_in_a_page(api):
    client, db, caller = api
    tees = [_tee(caller), _tee(caller, name="White")]
    db.user_tees.get_user_tees = AsyncMock(return_value=tees)

    response = client.get("/api/v1/me/tees")

    assert response.status_code == 200
    assert response.json() == {"items": [tee.model_dump(mode="json") for tee in tees], "next_cursor": None}
    db.user_tees.get_user_tees.assert_awaited_once_with(str(caller.id), course_id=None)


def test_creating_a_tee_stores_it_for_the_caller(api):
    client, db, caller = api
    db.user_tees.create_user_tee = AsyncMock(side_effect=lambda tee: tee)

    response = client.post("/api/v1/me/tees", json={"name": "Blue", "hole_yardages": {"1": 350}})

    assert response.status_code == 201
    assert response.json()["user_id"] == str(caller.id)
    assert response.json()["hole_yardages"] == {"1": 350}


def test_patching_a_tee_merges_hole_yardages_by_hole(api):
    client, db, caller = api
    tee = _tee(caller, hole_yardages={1: 350, 2: 410})
    db.user_tees.get_user_tee = AsyncMock(return_value=tee)
    db.user_tees.update_user_tee = AsyncMock(return_value=tee)

    response = client.patch(f"/api/v1/me/tees/{tee.id}", json={"hole_yardages": {"02": None, "3": 160}})

    assert response.status_code == 200
    merge = _kwargs(db.user_tees.update_user_tee)["merge"]
    assert merge(tee) == {"hole_yardages": {1: 350, 3: 160}}
    assert merge(tee.model_copy(update={"hole_yardages": {2: 410, 4: 520}})) == {"hole_yardages": {3: 160, 4: 520}}


def test_patching_a_tee_without_yardages_changes_only_what_was_sent(api):
    client, db, caller = api
    tee = _tee(caller)
    db.user_tees.get_user_tee = AsyncMock(return_value=tee)
    db.user_tees.update_user_tee = AsyncMock(return_value=tee)

    response = client.patch(f"/api/v1/me/tees/{tee.id}", json={"slope_rating": None})

    assert response.status_code == 200
    assert _kwargs(db.user_tees.update_user_tee) == {
        "user_id": str(caller.id), "rating_layout": None, "rate_coverage": True, "merge": None, "slope_rating": None,
    }


def test_null_yardages_clear_every_hole(api):
    client, db, caller = api
    tee = _tee(caller, hole_yardages={1: 350})
    db.user_tees.get_user_tee = AsyncMock(return_value=tee)
    db.user_tees.update_user_tee = AsyncMock(return_value=tee)

    client.patch(f"/api/v1/me/tees/{tee.id}", json={"hole_yardages": None})

    assert _kwargs(db.user_tees.update_user_tee)["hole_yardages"] == {}


def test_patching_someone_elses_tee_is_not_found(api):
    client, db, caller = api
    db.user_tees.get_user_tee = AsyncMock(return_value=None)
    db.user_tees.update_user_tee = AsyncMock()

    response = client.patch(f"/api/v1/me/tees/{uuid4()}", json={"hole_yardages": {"1": 300}})

    assert response.status_code == 404
    db.user_tees.get_user_tee.assert_awaited_once()
    assert _kwargs(db.user_tees.get_user_tee) == {"user_id": str(caller.id)}
    db.user_tees.update_user_tee.assert_not_awaited()


@pytest.mark.parametrize(
    "body",
    [
        {"hole_yardages": {"19": 300}},
        {"hole_yardages": {"1": -5}},
        {"hole_yardages": {"1": True}},
        {"hole_yardages": {"01": None, "1": 300}},
        {"hole_yardages": [300]},
        {"name": None},
        {"course_rating": True},
    ],
    ids=["hole-19", "negative", "bool", "same-hole-twice", "not-a-map", "null-name", "bool-rating"],
)
def test_tee_patch_rejects_malformed_input(api, body):
    client, db, _ = api
    db.user_tees.update_user_tee = AsyncMock()

    response = client.patch(f"/api/v1/me/tees/{uuid4()}", json=body)

    assert response.status_code == 422
    db.user_tees.update_user_tee.assert_not_awaited()


def test_deleting_a_tee_deletes_only_the_callers(api):
    client, db, caller = api
    db.user_tees.delete_user_tee = AsyncMock(return_value=True)
    tee_id = uuid4()

    response = client.delete(f"/api/v1/me/tees/{tee_id}")

    assert response.status_code == 204
    db.user_tees.delete_user_tee.assert_awaited_once_with(str(tee_id), user_id=str(caller.id))


def _friendship(caller, friend_id, status="pending"):
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    return {
        "id": uuid4(), "requester_id": caller.id, "addressee_id": friend_id, "status": status,
        "created_at": now, "updated_at": now, "requester_name": "Golfer", "addressee_name": "Friend",
    }


def test_my_friendships_come_back_in_a_page(api):
    client, db, caller = api
    row = _friendship(caller, str(uuid4()))
    db.friendships.list_for_user = AsyncMock(return_value=[row])

    response = client.get("/api/v1/me/friends?status=pending")

    assert response.status_code == 200
    assert response.json()["next_cursor"] is None
    assert [item["id"] for item in response.json()["items"]] == [str(row["id"])]
    db.friendships.list_for_user.assert_awaited_once_with(str(caller.id), status="pending")


def test_adding_a_friend_sends_the_request_from_the_caller(api):
    client, db, caller = api
    friend = make_user(uuid4())
    db.users.get_user_by_friend_code = AsyncMock(return_value=friend)
    db.friendships.send_request = AsyncMock(return_value=_friendship(caller, friend.id))

    response = client.post("/api/v1/me/friends", json={"addressee_friend_code": "abcd-1234"})

    assert response.status_code == 201
    db.users.get_user_by_friend_code.assert_awaited_once_with("ABCD-1234")
    db.friendships.send_request.assert_awaited_once_with(str(caller.id), str(friend.id))


def test_answering_a_request_acts_as_the_caller(api):
    client, db, caller = api
    row = _friendship(caller, str(uuid4()), status="accepted")
    db.friendships.update_status = AsyncMock(return_value=row)

    response = client.patch(f"/api/v1/me/friends/{row['id']}", json={"status": "accepted"})

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    db.friendships.update_status.assert_awaited_once_with(str(row["id"]), str(caller.id), "accepted")


def test_removing_someone_elses_friendship_is_not_found(api):
    client, db, caller = api
    db.friendships.remove = AsyncMock(return_value=False)
    friendship_id = uuid4()

    response = client.delete(f"/api/v1/me/friends/{friendship_id}")

    assert response.status_code == 404
    db.friendships.remove.assert_awaited_once_with(str(friendship_id), str(caller.id))


def test_accepted_friends_carry_their_handicap(api):
    client, db, caller = api
    friend = make_user(uuid4())
    db.friendships.list_for_user = AsyncMock(return_value=[_friendship(caller, friend.id, status="accepted")])
    db.users.get_user = AsyncMock(return_value=friend)
    histories = SimpleNamespace(load=AsyncMock(return_value=SimpleNamespace(handicap_index=8.4, newest_first=[])))
    client.app.dependency_overrides[get_histories] = lambda: histories

    response = client.get("/api/v1/me/friends")

    assert response.status_code == 200
    assert response.json()["items"][0]["friend_handicap_index"] == 8.4
    histories.load.assert_awaited_once_with(friend)
