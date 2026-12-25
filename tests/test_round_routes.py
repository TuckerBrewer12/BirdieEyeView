from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api.request_models import HoleScoreUpdate
from api.round_responses import round_detail
from api.routers import rounds
from tests.helpers import histories_of, make_mock_database, make_round, make_user


def test_update_round_request_rejects_duplicate_holes():
    with pytest.raises(ValidationError):
        rounds.UpdateRoundRequest(hole_scores=[{"hole_number": 1}, {"hole_number": 1}])


def test_hole_score_update_rejects_putts_above_strokes():
    with pytest.raises(ValidationError):
        HoleScoreUpdate(hole_number=1, strokes=2, putts=3)


def _database_of(user, own_rounds, *, owner_of_any_id=None):
    async def get_rounds_for_user(user_id, *, limit):
        assert (user_id, limit) == (user.id, None)
        return own_rounds

    db = make_mock_database()
    db.rounds.get_round_owner_id = AsyncMock(return_value=owner_of_any_id)
    db.rounds.get_round = AsyncMock()
    db.rounds.get_rounds_for_user = get_rounds_for_user
    return db


@pytest.mark.asyncio
async def test_round_detail_comes_from_the_golfers_history_without_reading_the_round_again():
    user = make_user(uuid4())
    wanted = make_round(uuid4())
    db = _database_of(user, [make_round(uuid4()), wanted, make_round(uuid4())])

    detail = await rounds.get_round(UUID(wanted.id), db, user, histories_of(db))

    assert detail == round_detail(wanted)
    db.rounds.get_round_owner_id.assert_not_awaited()
    db.rounds.get_round.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("owner", "status"),
    [("someone else", 403), (None, 404), ("the golfer", 404)],
    ids=["someone-elses", "missing", "gone-from-the-golfers-history"],
)
async def test_a_round_outside_the_golfers_history_is_refused_and_never_read(owner, status):
    user = make_user(uuid4())
    owner_id = {"someone else": str(uuid4()), "the golfer": user.id}.get(owner)
    db = _database_of(user, [make_round(uuid4())], owner_of_any_id=owner_id)
    round_id = uuid4()

    with pytest.raises(HTTPException) as refused:
        await rounds.get_round(round_id, db, user, histories_of(db))

    assert refused.value.status_code == status
    db.rounds.get_round_owner_id.assert_awaited_once_with(str(round_id))
    db.rounds.get_round.assert_not_awaited()
