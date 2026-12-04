
import pytest

from api.routers import courses


NINE_HOLES = [{"number": n, "par": 4, "handicap": n} for n in range(1, 10)]


def test_create_course_request_rejects_a_repeated_handicap_rank():
    with pytest.raises(ValueError, match="handicap rank"):
        courses.CreateCourseRequest(name="Pebble", holes=[*NINE_HOLES[:8], {"number": 9, "par": 4, "handicap": 1}])


@pytest.mark.parametrize("count", [9, 18])
def test_create_course_request_accepts_nine_or_eighteen_holes(count):
    holes = [{"number": n, "par": 4, "handicap": n} for n in range(1, count + 1)]

    assert len(courses.CreateCourseRequest(name="Pebble", holes=holes).holes) == count


def test_update_course_request_accepts_nine_hole_par_and_nullable_location():
    request = courses.UpdateCourseRequest(par=36, location=None)

    assert request.model_dump(exclude_unset=True) == {"par": 36, "location": None}


def test_update_course_request_rejects_null_name():
    with pytest.raises(ValueError, match="name cannot be null"):
        courses.UpdateCourseRequest(name=None)
