import re
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from database.repositories.round_repo import RoundRepositoryDB
from models import FRONT_NINE

pytestmark = pytest.mark.asyncio

COURSE_ID, TEE_ID, USER_TEE_ID, USER_ID = uuid4(), uuid4(), uuid4(), uuid4()


class FakeConnection:
    def __init__(self, tables):
        self.tables = tables
        self.queries = []

    async def fetch(self, sql, values):
        table = re.search(r"FROM (\w+\.\w+)", sql).group(1)
        column = re.search(r"WHERE (\w+) = ANY", sql).group(1)
        self.queries.append(table)
        return [row for row in self.tables.get(table, []) if row[column] in values]


def _round_row(*, course_id=None, tee_id=None, tee_box_played=None, user_tee_id=None, course_name_played=None):
    return {
        "id": uuid4(),
        "user_id": USER_ID,
        "course_id": course_id,
        "tee_id": tee_id,
        "user_tee_id": user_tee_id,
        "round_date": None,
        "notes": None,
        "course_name_played": course_name_played,
        "tee_box_played": tee_box_played,
        "intended_holes": None,
        "supplied_total_putts": None,
        "supplied_total_gir": None,
    }


def _score_rows(round_row, strokes):
    return [
        {
            "round_id": round_row["id"],
            "hole_number": number,
            "strokes": strokes,
            "net_score": None,
            "putts": 2,
            "shots_to_green": None,
            "fairway_hit": None,
            "green_in_regulation": None,
            "par_played": None,
            "handicap_played": None,
            "played": True,
        }
        for number in range(1, 19)
    ]


def _tables(round_rows, strokes):
    return {
        "users.hole_scores": [row for round_row, s in zip(round_rows, strokes) for row in _score_rows(round_row, s)],
        "courses.courses": [
            {
                "id": COURSE_ID,
                "name": "Fake Links",
                "external_course_id": None,
                "location": None,
                "total_holes": 18,
                "par": 72,
                "user_id": None,
            }
        ],
        "courses.holes": [
            {"course_id": COURSE_ID, "hole_number": number, "par": 4, "handicap": number} for number in range(1, 19)
        ],
        "courses.tees": [
            {"id": TEE_ID, "course_id": COURSE_ID, "color": "Blue", "slope_rating": 125, "course_rating": 72.1}
        ],
        "courses.tee_yardages": [
            {"tee_id": TEE_ID, "hole_number": number, "yardage": 350 + number} for number in range(1, 19)
        ],
        "courses.tee_ratings": [
            {"tee_id": TEE_ID, "hole_numbers": list(FRONT_NINE), "course_rating": 36.2, "slope_rating": 124}
        ],
        "users.user_tees": [
            {
                "id": USER_TEE_ID,
                "user_id": USER_ID,
                "course_id": COURSE_ID,
                "name": "Combo",
                "slope_rating": 127,
                "course_rating": 72.5,
                "hole_yardages": {"1": 415},
                "created_at": datetime(2026, 9, 7, tzinfo=timezone.utc),
            }
        ],
        "users.user_tee_ratings": [],
    }


async def test_rounds_in_a_history_each_get_their_own_scores_course_and_tee():
    by_tee_id = _round_row(course_id=COURSE_ID, tee_id=TEE_ID)
    custom = _round_row(course_id=COURSE_ID, tee_box_played="White", user_tee_id=USER_TEE_ID)
    unlinked = _round_row(course_name_played="Somewhere")
    rows = [by_tee_id, custom, unlinked]
    conn = FakeConnection(_tables(rows, strokes=[4, 5, 6]))

    rounds = await RoundRepositoryDB(None, None)._assemble_rounds(conn, rows)

    assert [round_.id for round_ in rounds] == [str(row["id"]) for row in rows]
    assert [round_.calculate_total_score() for round_ in rounds] == [72, 90, 108]
    assert [round_.tee_box for round_ in rounds] == ["Blue", "White", None]
    assert rounds[0].get_tee().get_rating(FRONT_NINE).course_rating == 36.2
    assert rounds[0].get_tee().hole_yardages[18] == 368
    assert rounds[1].user_tee.name == "Combo" and rounds[0].user_tee is None
    assert rounds[2].course is None and rounds[2].course_name_played == "Somewhere"


async def test_a_round_without_a_course_or_tees_reads_only_its_scores():
    row = _round_row(course_name_played="Somewhere")
    conn = FakeConnection(_tables([row], strokes=[5]))

    round_ = await RoundRepositoryDB(None, None)._assemble_round(conn, row)

    assert round_.calculate_total_score() == 90
    assert conn.queries == ["users.hole_scores"]


async def test_a_stored_tee_box_skips_the_tee_colour_lookup():
    row = _round_row(course_id=COURSE_ID, tee_id=TEE_ID, tee_box_played="Blue")
    conn = FakeConnection(_tables([row], strokes=[4]))

    await RoundRepositoryDB(None, None)._assemble_round(conn, row)

    assert conn.queries.count("courses.tees") == 1


async def test_no_rounds_read_nothing():
    conn = FakeConnection({})

    assert await RoundRepositoryDB(None, None)._assemble_rounds(conn, []) == []
    assert conn.queries == []
