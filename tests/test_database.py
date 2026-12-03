from uuid import uuid4

import pytest

from database.converters import (
    course_from_rows,
    course_to_row,
    hole_score_from_row,
    user_tee_from_row,
)
from database.exceptions import DatabaseFaultError
from models import Course, Hole, HoleScore, Round


def _round_row(round_id, *, course_id=None, course_name_played=None, tee_box_played=None, total_score=80):
    return {
        "id": round_id,
        "user_id": uuid4(),
        "course_id": course_id,
        "tee_id": None,
        "round_date": None,
        "total_score": total_score,
        "adjusted_gross_score": None,
        "score_differential": None,
        "is_complete": True,
        "holes_played": 18,
        "weather_conditions": None,
        "notes": None,
        "course_name_played": course_name_played,
        "tee_box_played": tee_box_played,
        "user_tee_id": None,
    }


def _hole_score_row(*, hole_number=1, strokes=5, par_played=4, handicap_played=7):
    return {
        "hole_number": hole_number,
        "strokes": strokes,
        "net_score": None,
        "putts": 2,
        "shots_to_green": 3,
        "fairway_hit": True,
        "green_in_regulation": False,
        "par_played": par_played,
        "handicap_played": handicap_played,
    }


def test_hole_score_converter_null_par_played():
    row = _hole_score_row(par_played=None, handicap_played=None)
    hs = hole_score_from_row(row)
    assert hs.par_played is None
    assert hs.to_par() is None


def _course_row(*, total_holes, par):
    return {
        "id": uuid4(), "name": "Nine Hole Course", "external_course_id": None,
        "location": None, "par": par, "total_holes": total_holes, "user_id": None,
    }


def _hole_rows(numbers, par=4):
    return [{"hole_number": n, "par": par, "handicap": n} for n in numbers]


def test_course_converter_loads_nine_hole_layout():
    course = course_from_rows(_course_row(total_holes=9, par=36), _hole_rows(range(1, 10)), [], {})

    assert course.total_holes == 9
    assert course.get_par() == 36

    scores = [HoleScore(hole_number=n, strokes=5) for n in range(1, 10)]
    round_ = Round(course=course, hole_scores=scores)
    assert round_.is_complete() is True
    assert round_.get_par() == 36
    assert round_.total_to_par() == 9


def test_course_converter_null_total_holes_keeps_legacy_inference():
    nine = course_from_rows(_course_row(total_holes=None, par=36), _hole_rows(range(1, 10)), [], {})
    eighteen = course_from_rows(_course_row(total_holes=None, par=72), _hole_rows(range(1, 19)), [], {})

    assert nine.total_holes is None
    assert nine.get_par() is None
    assert eighteen.get_par() == 72


def test_course_to_row_prefers_declared_total_holes():
    declared = Course(name="Nine", total_holes=9, holes=[Hole(number=1, par=4)])
    legacy = Course(name="Legacy", holes=[Hole(number=n, par=4) for n in range(1, 19)])

    assert course_to_row(declared)["total_holes"] == 9
    assert course_to_row(legacy)["total_holes"] == 18
    assert course_to_row(Course(name="Empty"))["total_holes"] is None


@pytest.mark.parametrize(
    "numbers, expected",
    [(range(1, 10), 9), (range(1, 6), None), (range(10, 19), None), ([*range(1, 9), 10], None)],
)
def test_course_to_row_keeps_exact_front_nine_layout(numbers, expected):
    course = Course(name="Scanned", holes=[Hole(number=n, par=4) for n in numbers])
    assert course_to_row(course)["total_holes"] == expected


@pytest.mark.parametrize('yardages', ['{"1":400,"01":500}', '{"1":true}', '[]', 'not json'])
def test_user_tee_converter_rejects_invalid_stored_yardages(yardages):
    row = {
        'id': uuid4(), 'user_id': uuid4(), 'course_id': None, 'name': 'Blue',
        'slope_rating': None, 'course_rating': None, 'hole_yardages': yardages, 'created_at': None,
    }
    with pytest.raises(DatabaseFaultError, match='Invalid stored user tee data'):
        user_tee_from_row(row)
