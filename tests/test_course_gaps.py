from uuid import uuid4

import pytest

from database.exceptions import IntegrityError
from database.repositories.course_gaps import fill_hole_gaps
from models import Hole

COURSE_ID = uuid4()


class FakeConnection:
    def __init__(self, hole_with_handicap=None):
        self.hole_with_handicap = hole_with_handicap
        self.executed = []

    async def fetchval(self, _sql, *_args):
        return self.hole_with_handicap

    async def execute(self, _sql, *args):
        self.executed.append(args)


@pytest.mark.asyncio
async def test_fill_hole_gaps_rejects_a_back_nine_hole_on_a_nine_hole_course_before_writing():
    conn = FakeConnection()

    with pytest.raises(IntegrityError, match="outside the declared course layout"):
        await fill_hole_gaps(conn, COURSE_ID, 9, [Hole(number=2, par=4), Hole(number=12, par=4)])

    assert conn.executed == []


@pytest.mark.asyncio
async def test_fill_hole_gaps_drops_a_handicap_another_hole_already_has_and_clears_the_stored_par():
    conn = FakeConnection(hole_with_handicap=7)

    await fill_hole_gaps(conn, COURSE_ID, 18, [Hole(number=3, par=4, handicap=1)])

    assert conn.executed == [(COURSE_ID, 3, 4, None), (COURSE_ID,)]


@pytest.mark.asyncio
async def test_fill_hole_gaps_skips_holes_without_a_number_and_keeps_the_stored_par_without_a_hole_par():
    conn = FakeConnection()

    await fill_hole_gaps(conn, COURSE_ID, None, [Hole(par=4), Hole(number=5, handicap=2)])

    assert conn.executed == [(COURSE_ID, 5, None, 2)]
