import pytest

from services.scan_photos import PhotosDontPair, join_photos, without_photo_marker
from services.scorecard_sections import NEXT_PHOTO

FRONT = "| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |"
BACK = "| HOLE | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |"


@pytest.mark.parametrize(("first", "second", "front"), [(FRONT, BACK, 1), (BACK, FRONT, 2)])
def test_the_front_nine_comes_first_whatever_the_upload_order(first, second, front):
    joined = join_photos(first, second)

    assert (joined.text, joined.front) == (f"{FRONT}\n\n{NEXT_PHOTO}\n\n{BACK}", front)
    assert joined.showing([2, 7]) == (front,)
    assert joined.showing([12]) == (3 - front,)
    assert joined.showing([7, 12]) == joined.showing([]) == (1, 2)


def test_a_refused_pair_holds_no_card_text():
    with pytest.raises(PhotosDontPair) as refused:
        join_photos(f"{FRONT}\n| Tucker | 5 |", "| Tucker | 5 |")

    assert (str(refused.value), refused.value.photos) == ("HOLE_NUMBERS_NOT_FOUND", (2,))


def test_only_marker_lines_are_cleaned_and_other_text_is_returned_unchanged():
    text = f"{FRONT}\r\n| Tucker |\x85"

    assert without_photo_marker(text) is text
    assert without_photo_marker(f"{FRONT}\n {NEXT_PHOTO} \n{NEXT_PHOTO}\n{BACK}") == f"{FRONT}\n{BACK}"
    nested = NEXT_PHOTO[:5] + NEXT_PHOTO + NEXT_PHOTO[5:]
    assert NEXT_PHOTO not in without_photo_marker(f"{nested}\n{NEXT_PHOTO}").splitlines()
