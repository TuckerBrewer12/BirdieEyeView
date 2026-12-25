from uuid import uuid4

import pytest

from database.exceptions import IntegrityError
from database.repositories.course_gaps import fill_hole_gaps, fill_tee_gaps
from models import Hole

COURSE_ID = uuid4()
TEE_ID = uuid4()


class FakeConnection:
    def __init__(self, stored_handicaps=None):
        self.stored_handicaps = stored_handicaps or {}
        self.executed = []
        self.calls = 0

    async def fetch(self, _sql, *_args):
        self.calls += 1
        return [{"hole_number": number, "handicap": handicap} for number, handicap in self.stored_handicaps.items()]

    async def fetchrow(self, _sql, *_args):
        self.calls += 1
        return {"id": TEE_ID, "slope_rating": 125, "course_rating": 71.2}

    async def execute(self, _sql, *args):
        self.calls += 1
        self.executed.append(args)

    async def executemany(self, _sql, rows):
        self.calls += 1
        self.executed.extend(rows)


@pytest.mark.asyncio
async def test_fill_hole_gaps_rejects_a_back_nine_hole_on_a_nine_hole_course_before_writing():
    conn = FakeConnection()

    with pytest.raises(IntegrityError, match="outside the declared course layout"):
        await fill_hole_gaps(conn, COURSE_ID, 9, [Hole(number=2, par=4), Hole(number=12, par=4)])

    assert conn.executed == []


@pytest.mark.asyncio
async def test_fill_hole_gaps_drops_a_handicap_another_hole_already_has_and_clears_the_stored_par():
    conn = FakeConnection({7: 1})

    await fill_hole_gaps(conn, COURSE_ID, 18, [Hole(number=3, par=4, handicap=1)])

    assert conn.executed == [(COURSE_ID, 3, 4, None), (COURSE_ID,)]


@pytest.mark.asyncio
async def test_fill_hole_gaps_skips_holes_without_a_number_and_keeps_the_stored_par_without_a_hole_par():
    conn = FakeConnection()

    await fill_hole_gaps(conn, COURSE_ID, None, [Hole(par=4), Hole(number=5, handicap=2)])

    assert conn.executed == [(COURSE_ID, 5, None, 2)]


@pytest.mark.asyncio
async def test_fill_hole_gaps_gives_a_repeated_handicap_to_the_first_hole_that_can_take_it():
    conn = FakeConnection({1: 7, 2: None, 3: None})

    await fill_hole_gaps(conn, COURSE_ID, 18, [Hole(number=number, handicap=5) for number in (1, 2, 3)])

    assert conn.executed == [(COURSE_ID, 1, None, 5), (COURSE_ID, 2, None, 5), (COURSE_ID, 3, None, None)]


@pytest.mark.asyncio
@pytest.mark.parametrize("holes", [1, 9, 18])
async def test_filling_gaps_takes_the_same_number_of_queries_for_any_number_of_holes(holes):
    hole_conn, tee_conn = FakeConnection(), FakeConnection()
    numbers = range(1, holes + 1)

    await fill_hole_gaps(hole_conn, COURSE_ID, 18, [Hole(number=n, par=4, handicap=n) for n in numbers])
    await fill_tee_gaps(tee_conn, COURSE_ID, 18, "Blue", None, None, {n: 400 for n in numbers}, None)

    assert (hole_conn.calls, len(hole_conn.executed)) == (3, holes + 1)
    assert (tee_conn.calls, len(tee_conn.executed)) == (3, holes + 1)
