from services.scorecard_sections import find_hole_column_map, find_unlabeled_section_col_map

BACK_NINE_WITHOUT_LABELS = [
    "| Tucker | 5 | 4 | 4 | 6 | 5 | 4 | 3 | 6 | 5 | 42 |",
    "| Putts | 2 | 2 | 1 | 2 | 2 | 2 | 1 | 2 | 2 | 16 |",
    "| 4 | 3 | 5 | 4 | 4 | 3 | 5 | 4 | 4 | 36 |",
    "| Putts | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 17 |",
    "| 5 | 4 | 6 | 5 | 4 | 4 | 6 | 5 | 5 | 44 |",
]


def test_unlabeled_par_row_maps_the_back_nine_from_the_first_cell() -> None:
    found = find_unlabeled_section_col_map(BACK_NINE_WITHOUT_LABELS, start_after_idx=1)

    assert found == ({hole: hole - 10 for hole in range(10, 19)}, 2)


def test_unlabeled_par_row_is_the_first_par_like_row_after_the_given_line() -> None:
    back_nine = {hole: hole - 10 for hole in range(10, 19)}

    assert find_unlabeled_section_col_map(BACK_NINE_WITHOUT_LABELS, start_after_idx=2) == (back_nine, 4)
    assert find_unlabeled_section_col_map(BACK_NINE_WITHOUT_LABELS, start_after_idx=4) is None


def test_hole_column_map_needs_a_header_starting_at_hole_one() -> None:
    back_header = "| HOLE | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |"
    front_header = "| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |"

    assert find_hole_column_map([back_header]) is None
    assert find_hole_column_map([back_header, front_header]) is None
    assert find_hole_column_map([front_header]) == {hole: hole for hole in range(1, 10)}
