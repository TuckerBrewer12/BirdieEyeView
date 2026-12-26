import pytest

from services.scorecard_row_positions import place_rows

FRONT = list(range(1, 10))
SHOTS = [3, 2, 3, 4, 1, 3, 2, 3, 5]
PUTTS = [2, 1, 2, 2, 2, 3, 2, 1, 2]
SCORES = [5, 3, 5, 6, 3, 6, 4, 4, 7]
OUT = 43
WIDTH = 11


def row(values, out=""):
    return ["", *("" if value is None else str(value) for value in values), str(out)]


def replaced(values, hole, value):
    return [*values[:hole - 1], value, *values[hole:]]


def without(cells, *holes):
    return [cell for col, cell in enumerate(cells) if col not in holes]


def place(score, shots=None, putts=None):
    rows = {"score": score, "shots": shots or row(SHOTS), "putts": putts or row(PUTTS)}
    return place_rows(rows, {hole: hole for hole in FRONT}, WIDTH, pars=dict.fromkeys(FRONT, 0), to_par=False)


def read(placed, kind="score"):
    return [placed.values[kind][hole] for hole in FRONT]


def assert_nine_is_blank(placed):
    assert read(placed) == [None] * 9
    assert (placed.calculated, placed.unplaced) == (set(), set(FRONT))


@pytest.mark.parametrize("hole", [1, 4, 6, 9])
def test_a_dropped_score_is_worked_out_in_the_only_hole_where_the_rest_adds_up(hole):
    placed = place(without(row(SCORES), hole))

    assert read(placed) == SCORES
    assert (placed.calculated, placed.unplaced) == ({hole}, set())


@pytest.mark.parametrize("hole", [7, 8])
def test_places_that_agree_on_every_hole_count_as_one(hole):
    placed = place(without(row(SCORES), hole))

    assert read(placed) == SCORES
    assert (placed.calculated, placed.unplaced) == ({7, 8}, set())


def test_places_that_disagree_about_one_hole_leave_the_whole_nine_blank():
    assert_nine_is_blank(place(without(row(SCORES), 4), putts=row(replaced(PUTTS, 4, None))))


@pytest.mark.parametrize("putts", [
    replaced(PUTTS, 1, 3),
    [None] * 9,
], ids=["one hole never adds up", "no putts"])
def test_a_nine_that_does_not_add_up_is_blank(putts):
    assert_nine_is_blank(place(without(row(SCORES), 4), putts=row(putts)))


def test_two_holes_adding_up_are_not_enough_proof():
    assert_nine_is_blank(place(without(row(SCORES), 1), putts=row([*PUTTS[:3], *[None] * 6])))


def test_more_cells_missing_than_can_be_placed_leave_the_nine_blank():
    assert_nine_is_blank(place(without(row(SCORES), 2, 5, 8)))


def test_two_short_rows_never_prove_each_other():
    assert_nine_is_blank(place(without(row(SCORES), 4), shots=without(row(SHOTS), 1)))


def test_rows_that_fit_the_header_are_left_alone():
    assert place(row(SCORES)) is None
    assert place(row(replaced(SCORES, 4, 7))) is None


def test_a_printed_total_no_shift_explains_changes_nothing():
    assert place(row(SCORES, out=OUT + 5)) is None


@pytest.mark.parametrize(("out", "putts", "expected"), [
    (OUT, PUTTS, SCORES),
    (OUT, [None] * 9, [None] * 9),
    ("", PUTTS, SCORES),
    ("", replaced(PUTTS, 9, 4), [None] * 9),
], ids=["proven", "only a total", "no total", "no total and a misread putt"])
def test_an_extra_blank_that_hides_a_dropped_score_is_noticed(out, putts, expected):
    placed = place(["", "", *without(row(SCORES, out=out), 0, 4)], putts=row(putts))

    assert read(placed) == expected


@pytest.mark.parametrize("cells", [
    [*without(row(SCORES, out=OUT), 4), ""],
    ["", "2", *without(row(SCORES), 0)],
], ids=["the total sits in hole 9", "an extra digit pushed the scores along"])
def test_a_score_only_nine_that_slid_is_blank(cells):
    placed = place_rows({"score": cells}, {hole: hole for hole in FRONT}, WIDTH, pars=dict.fromkeys(FRONT, 0), to_par=False)

    assert_nine_is_blank(placed)


def test_a_total_that_matches_only_one_of_the_places_does_not_settle_a_nine():
    back = {hole: hole - 9 for hole in range(10, 19)}
    cells = ["", "1", "1", "0", "1", "0", "1", "0", "1", "5", "10"]

    placed = place_rows({"score": cells}, back, 12, pars=dict.fromkeys(back, 4), to_par=True)

    assert set(placed.values["score"].values()) == {None}


def test_totals_pushed_one_column_over_show_which_nine_slid():
    col_map = {hole: hole if hole < 10 else hole + 1 for hole in range(1, 19)}
    front, back = [1, 0, 1, 0, 1, 0, 0, 1, 0], [0, 0, 1, 0, 1, 0, 0, 1, 0]
    cells = ["", *map(str, [*front, 4, *without(back, 2), 3, 7]), ""]

    placed = place_rows({"score": cells}, col_map, 22, pars=dict.fromkeys(col_map, 4), to_par=True)

    assert read(placed) == front
    assert placed.unplaced == set(range(10, 19))


def test_one_misread_score_beside_a_printed_total_is_not_a_slid_row():
    rows = {"score": row(replaced(SCORES, 9, 9), out=OUT), "shots": row(SHOTS), "putts": row(PUTTS)}

    placed = place_rows(
        {kind: [*cells, ""] for kind, cells in rows.items()}, {hole: hole for hole in FRONT}, WIDTH + 1,
        pars=dict.fromkeys(FRONT, 0), to_par=False,
    )

    assert placed is None


def test_a_slid_nine_is_noticed_when_its_total_slid_into_the_last_hole():
    col_map = {hole: hole if hole < 10 else hole + 1 for hole in range(1, 19)}
    to_par = [1, -1, 1, 2, -1, 2, 0, 0, 3]
    score = ["", *map(str, [*without(to_par, 3), 7]), "", *map(str, [*to_par, 7, 19])]
    stats = {kind: [*row(values), *map(str, values), "", ""] for kind, values in (("shots", SHOTS), ("putts", PUTTS))}

    placed = place_rows({"score": score, **stats}, col_map, 22, pars=dict.fromkeys(col_map, 4), to_par=True)

    assert read(placed) == to_par
    assert placed.unplaced == set()


def test_a_nine_nobody_played_is_not_flagged():
    col_map = {hole: hole if hole < 10 else hole + 1 for hole in range(1, 19)}
    rows = {
        kind: [*row(values), *[""] * 10] for kind, values in (("score", SCORES), ("shots", SHOTS), ("putts", PUTTS))
    }

    placed = place_rows(rows | {"score": without(rows["score"], 4)}, col_map, 21, pars=dict.fromkeys(col_map, 0), to_par=False)

    assert read(placed) == SCORES
    assert placed.unplaced == set()


def test_an_unsigned_birdie_without_putts_stays_blank_on_a_to_par_card():
    to_par = [1, -1, 1, 2, 1, 2, 0, 0, 3]
    rows = {"score": row(to_par), "shots": row(SHOTS), "putts": without(row([None] * 9), 4)}

    placed = place_rows(rows, {hole: hole for hole in FRONT}, WIDTH, pars=dict.fromkeys(FRONT, 4), to_par=True)

    assert read(placed) == [None, -1, None, 2, None, 2, 0, 0, 3]
    assert placed.unplaced == {1, 3, 5}
