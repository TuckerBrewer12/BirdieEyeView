import pytest

from models import Course, Tee
from models.tee import match_tees
from services.scan_service import ScannedTee, ScanService


def _svc() -> ScanService:
    return ScanService(db=None)  # type: ignore[arg-type]


def test_canonicalize_played_tee_box_prefers_existing_course_tee_label_on_yardage_match() -> None:
    service = _svc()
    course = Course(
        name="Half Moon Bay",
        tees=[
            Tee(
                color="White",
                slope_rating=123,
                course_rating=69.1,
                hole_yardages={1: 360, 2: 297, 3: 118, 4: 446, 5: 408, 6: 351, 7: 143, 8: 475, 9: 156},
            ),
            Tee(
                color="Blue",
                slope_rating=127,
                course_rating=70.8,
                hole_yardages={1: 376, 2: 332, 3: 140, 4: 481, 5: 431, 6: 365, 7: 155, 8: 500, 9: 166},
            ),
        ],
    )
    scan_tees = [
        ScannedTee(
            color="White M: 69.1/123",
            hole_yardages={1: 361, 2: 296, 3: 120, 4: 447, 5: 406, 6: 349, 7: 145, 8: 474, 9: 157},
        )
    ]

    canonical = service._canonicalize_played_tee_box(course, "White M: 69.1/123", scan_tees)
    assert canonical == "White"


def test_canonicalize_played_tee_box_never_invents_a_selection() -> None:
    service = _svc()
    course = Course(
        name="Single Tee Course",
        tees=[Tee(color="Gold", hole_yardages={1: 300, 2: 320, 3: 150})],
    )
    scan_tees = [ScannedTee(color="Gold", hole_yardages={1: 300, 2: 320, 3: 150})]

    assert service._canonicalize_played_tee_box(course, None, []) is None
    assert service._canonicalize_played_tee_box(course, None, scan_tees) is None


FRONT = {n: 300 + 5 * n for n in range(1, 10)}
BACK = {n: 300 + 5 * n for n in range(10, 19)}


def shorter(yardages: dict, by: int) -> dict:
    return {n: yards - by for n, yards in yardages.items()}


@pytest.mark.parametrize(
    ("card", "course", "expected"),
    [
        ({"BLUE TEES": BACK}, {"Blue": FRONT}, {"BLUE TEES": "Blue"}),
        ({"Blue/White Combo": BACK}, {"Blue": FRONT}, {}),
        ({"Blue": BACK}, {"Blue/White Combo": FRONT}, {}),
        ({"Blue Tees": BACK}, {"Blue": FRONT, "Blue Senior": shorter(FRONT, 60)}, {}),
        ({"Blue Tees": BACK, "Blue Senior": shorter(BACK, 60)}, {"Blue": FRONT}, {}),
        ({"Championship": BACK}, {"Back": FRONT}, {}),
        ({"Blue Tees": BACK | {9: 500}}, {"Blue": FRONT}, {}),
        ({"White": shorter(FRONT, 10) | BACK}, {"Blue": FRONT}, {}),
        ({"Championship": FRONT | BACK}, {"Blue": FRONT}, {"Championship": "Blue"}),
        ({"Blue Tees": FRONT | BACK, "blue": BACK}, {"Blue": FRONT}, {"blue": "Blue"}),
    ],
)
def test_a_card_tee_is_a_course_tee_only_when_nothing_else_could_be(card, course, expected):
    assert match_tees(card, course) == expected
