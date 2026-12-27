import pytest

from services.scorecard_sections import NEXT_PHOTO, find_hole_column_map, printed_nines, split_sections


def test_hole_column_map_needs_a_header_starting_at_hole_one() -> None:
    back_header = "| HOLE | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |"
    front_header = "| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |"

    assert find_hole_column_map([back_header]) is None
    assert find_hole_column_map([back_header, front_header]) is None
    assert find_hole_column_map([front_header]) == {hole: hole for hole in range(1, 10)}


def row(*cells) -> str:
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


FRONT, BACK, ALL = range(1, 10), range(10, 19), range(1, 19)
SCORES = row("Tucker", *[5] * 9, 45)


@pytest.mark.parametrize(("lines", "nines"), [
    ([row("HOLE", *FRONT, "OUT"), SCORES], [1]),
    ([row("HOLE", *BACK, "IN"), SCORES], [10]),
    ([row("", *BACK, "IN"), SCORES], [10]),
    ([row(*BACK, "IN", "TOT"), row(*[5] * 9, 45, 90)], [10]),
    ([row("INITIALS", *BACK, "IN", "TOT"), SCORES], [10]),
    ([row("HOLE", *ALL)], [1, 10]),
    ([row("HOLE", *FRONT, "OUT"), SCORES, "", row("HOLE", *BACK, "IN"), SCORES], [1, 10]),
    ([row("HOLE", *range(1, 13)), row("Tucker", *[5] * 12)], [1]),
    ([row("HOLE", *range(7, 19)), row("Tucker", *[5] * 12)], [10]),
    ([row("HOLE", *range(5, 14))], []),
    ([row("HOLE", *range(1, 9), "", "OUT"), SCORES], []),
    ([row("HOLE", *range(1, 5), 6, 5, *range(7, 10), "OUT")], []),
    ([row("HANDICAP", *FRONT, ""), SCORES], []),
    ([row("PAR", *FRONT, 45), SCORES], []),
    ([row("Blue", *FRONT, 45), SCORES], []),
    ([row("HOLE", *BACK, "IN"), row("HANDICAP", *FRONT, ""), SCORES], [10]),
    (["Holes 1 2 3 4 5 6 7 8 9"], []),
    ([], []),
], ids=[
    "front", "back", "no label", "no label column", "INITIALS as the label", "both nines in a row", "both nines in two tables",
    "holes 1 to 12", "holes 7 to 18", "neither nine whole", "only eight numbers", "numbers out of order", "a handicap row reads 1 to 9",
    "a par row", "a tee row", "a back nine with a handicap row that reads 1 to 9", "no table", "nothing",
])
def test_printed_nines_need_every_hole_number_of_a_nine_in_order(lines, nines):
    assert list(printed_nines(lines)) == nines


def test_a_printed_nine_starts_at_its_hole_row_table_and_keeps_later_tables():
    header, ratings, pars = row("HOLE", *BACK, "IN"), row("Blue", 71.2, 130), row("PAR", *[4] * 9, 36)

    assert printed_nines([ratings, "", header, SCORES, "Date:", pars]) == {
        10: ([header, SCORES, pars], {hole: hole - 9 for hole in BACK})
    }


def test_holes_of_the_other_nine_are_left_out_without_moving_a_cell():
    lines = [row("HOLE", *range(1, 13)), row("Tucker", *range(3, 15)), row("Sam", *range(3, 14))]

    rows, col_map = printed_nines(lines)[1]

    assert rows == [row("HOLE", *FRONT, "", "", ""), row("Tucker", *range(3, 12), "", "", ""), lines[2]]
    assert col_map == {hole: hole for hole in FRONT}


def test_the_marker_keeps_a_table_above_the_back_nine_out_of_the_front():
    front, back = [row("HOLE", *FRONT, "OUT"), SCORES], [row("HOLE", *BACK, "IN"), row("", *[6] * 9, 54)]
    ratings = row("Blue", *[400] * 9, 3600)

    sections = split_sections([*front, "", NEXT_PHOTO, "", ratings, "", *back])

    assert sections is not None
    assert [lines for lines, _ in sections] == [front, back]
