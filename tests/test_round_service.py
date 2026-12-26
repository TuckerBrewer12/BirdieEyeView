import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from database.exceptions import NotFoundError
from models import Course
from services.round_service import link_course


def fake_db(**rounds):
    @asynccontextmanager
    async def transaction():
        yield object()

    return SimpleNamespace(transaction=transaction, rounds=SimpleNamespace(**rounds))


def test_linking_a_missing_round_to_an_own_course_is_not_found():
    user_id = str(uuid4())
    db = fake_db(get_round=AsyncMock(return_value=None), link_course_to_round=AsyncMock())

    with pytest.raises(NotFoundError, match="Round not found"):
        asyncio.run(link_course(db, str(uuid4()), Course(id=str(uuid4()), user_id=user_id), user_id))

    db.rounds.link_course_to_round.assert_not_awaited()


def test_linking_a_master_course_does_not_load_the_round_first():
    linked = object()
    db = fake_db(get_round=AsyncMock(), link_course_to_round=AsyncMock(return_value=linked))

    assert asyncio.run(link_course(db, str(uuid4()), Course(id=str(uuid4())), str(uuid4()))) is linked

    db.rounds.get_round.assert_not_awaited()
