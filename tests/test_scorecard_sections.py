from services.scorecard_sections import find_hole_column_map


def test_hole_column_map_needs_a_header_starting_at_hole_one() -> None:
    back_header = "| HOLE | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |"
    front_header = "| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |"

    assert find_hole_column_map([back_header]) is None
    assert find_hole_column_map([back_header, front_header]) is None
    assert find_hole_column_map([front_header]) == {hole: hole for hole in range(1, 10)}
