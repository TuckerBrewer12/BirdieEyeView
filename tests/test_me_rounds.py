from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException

from api.pagination import PageCursor
from api.routers import me_rounds
from tests.helpers import histories_of, make_mock_database, make_round, make_user


def _rounds(count: int):
    return [make_round(uuid4()) for _ in range(count)]


@pytest.mark.asyncio
async def test_a_full_page_links_to_the_next_one_and_the_last_page_does_not():
    user = make_user(uuid4())
    db = make_mock_database()
    db.rounds.get_round_summaries_for_user = AsyncMock(side_effect=[_rounds(3), _rounds(1)])

    first = await me_rounds.list_my_rounds(PageCursor(limit=2, cursor=None), user, db)
    last = await me_rounds.list_my_rounds(PageCursor(limit=2, cursor=first["next_cursor"]), user, db)

    assert len(first["items"]) == 2 and first["next_cursor"]
    assert len(last["items"]) == 1 and last["next_cursor"] is None
    offsets = [call.kwargs["offset"] for call in db.rounds.get_round_summaries_for_user.await_args_list]
    assert offsets == [0, 2]
    assert db.rounds.get_round_summaries_for_user.await_args.args == (str(user.id),)


@pytest.mark.parametrize("cursor", ["not-a-cursor", "eyJvIjogLTF9", "eyJ4IjogMX0", "dHJ1ZQ"])
def test_a_cursor_the_server_did_not_write_is_refused(cursor):
    with pytest.raises(HTTPException) as refused:
        PageCursor(limit=10, cursor=cursor)

    assert refused.value.status_code == 422


@pytest.mark.asyncio
async def test_a_round_is_read_only_within_the_golfers_own_rounds():
    user = make_user(uuid4())
    round_id = uuid4()
    db = make_mock_database()
    db.rounds.get_round = AsyncMock(return_value=make_round(round_id))
    db.rounds.get_rounds_for_user = AsyncMock(return_value=[])
    db.rounds.get_round_owner_id = AsyncMock()

    detail = await me_rounds.get_my_round(round_id, user, db, histories_of(db))

    assert detail.id == str(round_id)
    db.rounds.get_round.assert_awaited_once_with(str(round_id), user_id=str(user.id))
    db.rounds.get_round_owner_id.assert_not_awaited()


@pytest.mark.asyncio
async def test_someone_elses_round_looks_like_no_round():
    db = make_mock_database()
    db.rounds.get_round = AsyncMock(return_value=None)
    db.rounds.get_rounds_for_user = AsyncMock(return_value=[])

    with pytest.raises(HTTPException) as refused:
        await me_rounds.get_my_round(uuid4(), make_user(uuid4()), db, histories_of(db))

    assert refused.value.status_code == 404
