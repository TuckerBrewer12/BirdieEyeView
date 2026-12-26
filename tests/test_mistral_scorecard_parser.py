import pytest

from services.mistral_scorecard_parser import (
    ParsedScorecardRows,
    _merge_parsed_halves,
    as_chosen_player,
    parse_mistral_scorecard_rows,
)
from services.scorecard_sections import split_sections


SAMPLE = """
HOLE 1 2 3 4 5 6 7 8 9 OUT 10 11 12 13 14 15 16 17 18 IN TOT
MEN'S HCP 10 8 18 2 12 4 16 6 14 1 13 9 5 17 15 11 3 7
Tucker 1 1 0 0 0 3 2 0 1 8 1 1 -1 2 2 1 2 1 1 10 18
R 1 2 1 1 0 3 0 2 1 11 2 3 2 1 1 1 0 2 1 13 24
PAR 5 3 4 4 3 5 4 4 5 37 4 5 4 4 3 4 3 4 4 35 72
""".strip()

SAMPLE_SHORT_NAME_AMBIGUOUS = """
HOLE 1 2 3 4 5 6 7 8 9
HANDICAP 9 1 7 3 5 2 8 4 6
TOT 9 9 9 9 9 9 9 9 9
T 1 1 1 1 1 1 1 1 1
""".strip()

SAMPLE_PIPE_G_ONLY = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| Handicap | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| G | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 |
|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
""".strip()

EAGLE_VINES_WITH_INITIALS = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT | INITIALS | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN | TOT |
| Tucker | 1 | 1 | 0 | 0 | 0 | 1 | 2 | 0 | 1 | 43 |  | 1 | 1 | 1 | 2 | 2 | 1 | 2 | 1 | 1 | 47 | 90 |
| PAR | 5 | 3 | 4 | 4 | 3 | 5 | 4 | 4 | 5 | 37 |  | 4 | 5 | 4 | 4 | 3 | 4 | 3 | 4 | 4 | 35 | 72 |
""".strip()

BLUE_ROCK_SPLIT = """
| Men's Handicap | 9 | 17 | 7 | 3 | 1 | 11 | 13 | 15 | 5 |  |
| RICK | 5 | 3 | 5 | 6 | 5 | 4 | 7 | 4 | 6 | 44 |
| TUCKER | 4 | 4 | 4 | 5 | 6 | 4 | 7 | 3 | 4 | 41 |
| KEN | 6 | 4 | 5 | 5 | 5 | 4 | 7 | 3 | 7 | 46 |
| VIC | 4 | 3 | 5 | 5 | 6 | 5 | 4 | 3 | 5 | 38 |
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |

| INITIALES | 346 | 167 | 355 | 380 | 551 | 413 | 196 | 167 | 412 | 378 |
|  | 12 | 16 | 4 | 10 | 18 | 2 | 14 | 6 | 8 |  |
|  | 5 | 3 | 5 | 5 | 7 | 5 | 5 | 5 | 5 | 45 |
|  | 4 | 4 | 4 | 4 | 5 | 6 | 6 | 5 | 7 | 45 |
|  | 6 | 3 | 5 | 5 | 6 | 6 | 4 | 6 | 7 | 46 |
|  | 5 | 3 | 5 | 5 | 5 | 5 | 4 | 4 | 4 | 40 |
|  | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |
""".strip()

INCOMPLETE_FULL_ROW = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN | TOT |
| Tucker | 4 | 4 | 4 | 5 | 6 | 4 | 7 | 3 | 4 | 41 |
""".strip()

MISALIGNED_SPLIT = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |
| Tucker | 4 | 4 | 4 | 5 | 6 | 4 | 7 | 3 | 4 | 41 |
| HOLE | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN |
|  | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 |  |
""".strip()


def test_single_row_hint_keeps_score_row_and_skips_putts_row() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE,
        user_context="scan tucker row only, final scores which are scored to par",
    )

    assert parsed.score_to_par_hint is True
    assert parsed.putts_row == []
    assert parsed.score_row[:9] == [1, 1, 0, 0, 0, 3, 2, 0, 1]
    assert parsed.score_row[9:18] == [1, 1, -1, 2, 2, 1, 2, 1, 1]


def test_extracts_par_row_with_out_in_tot_columns() -> None:
    parsed = parse_mistral_scorecard_rows(SAMPLE, user_context="scan tucker row only")
    assert parsed.par_row[:9] == [5, 3, 4, 4, 3, 5, 4, 4, 5]
    assert parsed.par_row[9:18] == [4, 5, 4, 4, 3, 4, 3, 4, 4]


def test_no_putting_or_gir_hint_suppresses_extra_rows() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE,
        user_context="scan tucker final scores to par, no putting or GIR",
    )
    assert parsed.score_to_par_hint is True
    assert parsed.score_row[:9] == [1, 1, 0, 0, 0, 3, 2, 0, 1]
    assert parsed.putts_row == []
    assert parsed.gir_row == []


@pytest.mark.parametrize(("user_context", "nine"), [
    ("scores written to par. 9 holes played. name on score row", True),
    ("Nine holes played", True),
    ("we played 9 holes", True),
    ("a 9-hole round", True),
    ("my name is Tucker. no putts recorded", False),
    ("19 holes played", False),
    ("18 holes played", False),
    (None, False),
])
def test_the_nine_holes_hint_is_read_from_the_card_context(user_context, nine) -> None:
    assert parse_mistral_scorecard_rows(SAMPLE, user_context=user_context).nine_holes_played is nine
    assert parse_mistral_scorecard_rows("", user_context=user_context).nine_holes_played is nine


def _split_card(sam_front, tucker_front, sam_back, tucker_back):
    def row(label, values):
        return "| " + " | ".join([label, *values]) + " |"
    header = "|---|" + "---|" * 10
    pars = ["4", "4", "3", "5", "4", "4", "3", "5", "4", "36"]
    return "\n".join([
        row("Hole", [*map(str, range(1, 10)), "Out"]), header, row("Par", pars),
        row("Sam", sam_front), row("Tucker", tucker_front), "",
        row("Hole", [*map(str, range(10, 19)), "In"]), header, row("Par", pars),
        row("Sam", sam_back), row("Tucker", tucker_back),
    ])


TUCKER_NINE = ["4", "5", "3", "5", "4", "5", "3", "6", "4", "39"]
SAM_NINE = ["5", "4", "4", "6", "5", "5", "4", "5", "4", "42"]
NO_NINE = [""] * 10


def test_a_named_golfers_front_nine_on_a_split_card_is_read_when_nine_holes_were_played():
    card = _split_card(SAM_NINE, TUCKER_NINE, NO_NINE, NO_NINE)

    nine = parse_mistral_scorecard_rows(card, user_context="my name is Tucker. no putts recorded. 9 holes played")
    eighteen = parse_mistral_scorecard_rows(card, user_context="my name is Tucker. no putts recorded")

    assert nine.score_row[:9] == [4, 5, 3, 5, 4, 5, 3, 6, 4]
    assert all(score is None for score in nine.score_row[9:])
    assert eighteen.score_row == []


def test_a_named_golfers_back_nine_on_a_split_card_is_read_when_nine_holes_were_played():
    card = _split_card(NO_NINE, NO_NINE, SAM_NINE, TUCKER_NINE)

    nine = parse_mistral_scorecard_rows(card, user_context="my name is Tucker. no putts recorded. 9 holes played")

    assert all(score is None for score in nine.score_row[:9])
    assert nine.score_row[9:18] == [4, 5, 3, 5, 4, 5, 3, 6, 4]


def _back_nine_table(*golfers: tuple[str, list[str]]) -> str:
    def row(label, values):
        return "| " + " | ".join([label, *values]) + " |"
    return "\n".join([
        row("Hole", [*map(str, range(10, 19)), "In"]), "|---|" + "---|" * 10,
        row("Par", ["4", "4", "3", "5", "4", "4", "3", "5", "4", "36"]),
        *(row(name, values) for name, values in golfers),
    ])


def test_a_table_printed_only_for_the_back_nine_is_read_onto_holes_10_to_18_when_nine_holes_were_played():
    card = _back_nine_table(("Sam", SAM_NINE), ("Tucker", TUCKER_NINE))

    named = parse_mistral_scorecard_rows(card, user_context="my name is Tucker. no putts recorded. 9 holes played")
    chosen = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded. 9 holes played", 1))
    eighteen = parse_mistral_scorecard_rows(card, user_context="my name is Tucker. no putts recorded")

    assert named.score_row == [None] * 9 + [4, 5, 3, 5, 4, 5, 3, 6, 4]
    assert named.par_row == [None] * 9 + [4, 4, 3, 5, 4, 4, 3, 5, 4]
    assert chosen.score_row == [None] * 9 + [5, 4, 4, 6, 5, 5, 4, 5, 4]
    assert eighteen.extraction_mode == "positional"


def test_single_letter_name_does_not_match_tot_substring_row() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE_SHORT_NAME_AMBIGUOUS,
        user_context="my name is T. scores written as raw strokes.",
    )

    assert parsed.score_row[:9] == [1, 1, 1, 1, 1, 1, 1, 1, 1]


def test_missing_named_player_row_does_not_fall_back_to_other_player() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE_PIPE_G_ONLY,
        user_context="my name is T. scores written to par. name on score row.",
    )

    assert parsed.score_row == []
    assert "Could not detect player score row" in parsed.warnings


def test_explicit_initials_column_preserves_back_nine_alignment() -> None:
    parsed = parse_mistral_scorecard_rows(
        EAGLE_VINES_WITH_INITIALS,
        user_context="my name is Tucker. no putts recorded. scores written to par",
    )

    assert parsed.score_row == [1, 1, 0, 0, 0, 1, 2, 0, 1, 1, 1, 1, 2, 2, 1, 2, 1, 1]
    assert parsed.par_row == [5, 3, 4, 4, 3, 5, 4, 4, 5, 4, 5, 4, 4, 3, 4, 3, 4, 4]


def test_split_tables_pair_unlabeled_back_row_by_player_ordinal() -> None:
    parsed = parse_mistral_scorecard_rows(
        BLUE_ROCK_SPLIT,
        user_context="my name is Tucker. no putts recorded",
    )

    assert parsed.extraction_mode == "2d_column_split"
    assert parsed.score_row == [4, 4, 4, 5, 6, 4, 7, 3, 4, 4, 4, 4, 4, 5, 6, 6, 5, 7]


def test_incomplete_named_full_row_is_rejected() -> None:
    parsed = parse_mistral_scorecard_rows(
        INCOMPLETE_FULL_ROW,
        user_context="my name is Tucker. no putts recorded",
    )

    assert parsed.score_row == []
    assert "Named player row is incomplete" in parsed.warnings


def test_misaligned_split_does_not_treat_hole_numbers_as_scores() -> None:
    parsed = parse_mistral_scorecard_rows(
        MISALIGNED_SPLIT,
        user_context="my name is Tucker. no putts recorded",
    )

    assert parsed.score_row == []
    assert "Player score row is incomplete across split tables" in parsed.warnings


def test_layout_hints_map_rows_from_each_supported_name_position() -> None:
    row_values = {
        "score": [4] * 9,
        "putts": [2] * 9,
        "shots": [2] * 9,
    }
    cases = [
        (["score", "putts", "shots"], "score"),
        (["shots", "score", "putts"], "shots"),
        (["putts", "shots", "score"], "putts"),
    ]

    for row_order, name_row in cases:
        lines = ["| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |"]
        for row_type in row_order:
            label = "Tucker" if row_type == name_row else ""
            values = " | ".join(str(value) for value in row_values[row_type])
            lines.append(f"| {label} | {values} |")
        context_order = ", ".join(
            "shots to green" if row_type == "shots" else row_type
            for row_type in row_order
        )
        context_name = "shots to green" if name_row == "shots" else name_row

        parsed = parse_mistral_scorecard_rows(
            "\n".join(lines),
            user_context=(
                f"my name is Tucker. name on {context_name} row. "
                f"row order: {context_order}"
            ),
        )

        assert parsed.score_row[:9] == row_values["score"]
        assert parsed.putts_row[:9] == row_values["putts"]
        assert parsed.shots_to_green_row[:9] == row_values["shots"]


def test_merge_parsed_halves_keeps_hidden_rows_and_what_was_worked_out_or_left_blank() -> None:
    front = ParsedScorecardRows(
        score_row=[1] * 9 + [None] * 9,
        raw_putts_row=[2] * 9 + [None] * 9,
        raw_shots_to_green_row=[1] * 9 + [None] * 9,
        calculated_row=[None, ["strokes"]] + [None] * 16,
        unplaced_holes=[7],
    )
    back = ParsedScorecardRows(
        score_row=[None] * 9 + [1] * 9,
        raw_putts_row=[None] * 9 + [2] * 9,
        raw_shots_to_green_row=[None] * 9 + [1] * 9,
        calculated_row=[None] * 17 + [["strokes"]],
        unplaced_holes=[12],
    )

    merged = _merge_parsed_halves(front, back)

    assert merged.raw_putts_row == [2] * 18
    assert merged.raw_shots_to_green_row == [1] * 18
    assert merged.calculated_row == [None, ["strokes"]] + [None] * 15 + [["strokes"]]
    assert merged.unplaced_holes == [7, 12]


NAME_IN_SECOND_CELL = """
| HOLE |  | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| Par |  | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
|  | d | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  |  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  |  | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 |
""".strip()

TO_PAR_CONTEXT = "my name is D. scores written to par. name on shots to green row. row order: shots to green, putts, score."


def test_player_name_is_found_in_a_second_label_cell() -> None:
    parsed = parse_mistral_scorecard_rows(NAME_IN_SECOND_CELL, user_context=TO_PAR_CONTEXT)

    assert parsed.player_row_found is True
    assert parsed.score_row[:9] == [0, 1, 0, 1, 0, 1, 0, 1, 0]
    assert parsed.shots_to_green_row[:9] == [2] * 9


SPLIT_WITH_UNLABELED_BACK_PAR = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT |
| R | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 36 |
| G | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  |
|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  |
|  | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 4 |

| INITIAL | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN | TOT |
|  | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 36 | 72 |
|  | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |  |  |
|  | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |  |  |
|  | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 5 | 9 |
""".strip()


def test_to_par_card_takes_par_rows_from_their_values_when_the_label_is_wrong_or_missing() -> None:
    parsed = parse_mistral_scorecard_rows(
        SPLIT_WITH_UNLABELED_BACK_PAR,
        user_context="my name is G. scores written to par. name on shots to green row. row order: shots to green, putts, score.",
    )

    assert parsed.par_row == [4] * 18
    assert parsed.score_row == [0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1]
    assert any("paired by ordinal" in line for line in parsed.diagnostics)
    assert sum("par row taken" in line for line in parsed.diagnostics) == 2


def test_strokes_card_never_takes_a_player_row_as_par() -> None:
    parsed = parse_mistral_scorecard_rows(BLUE_ROCK_SPLIT, user_context="my name is Tucker. no putts recorded")

    assert all(par is None for par in parsed.par_row)


SCORED_TO_PAR = "my name is D. scores written to par. row order: score, shots to green, putts."
EIGHTEEN_TO_PAR = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | OUT | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | IN | TOT |
| Par | 5 | 4 | 3 | 4 | 4 | 4 | 3 | 4 | 5 | 36 | 4 | 5 | 3 | 4 | 4 | 4 | 3 | 5 | 4 | 36 | 72 |
| D | 0 | 1 | 0 | 0 | 2 | 0 | 1 | 0 | 0 | 40 | 0 | 0 | 1 | 0 | 0 | 2 | 0 | 0 | 0 | 39 | 79 |
|  | 3 | 3 | 1 | 2 | 4 | 2 | 2 | 2 | 3 |  | 2 | 3 | 2 | 2 | 2 | 4 | 1 | 3 | 2 |  |  |
|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  |  |
""".strip()


def without_cell(card: str, line: int, cell: int) -> str:
    lines = card.splitlines()
    cells = lines[line].split("|")
    lines[line] = "|".join(cells[:cell + 1] + cells[cell + 2:])
    return "\n".join(lines)


def test_a_short_par_row_keeps_only_the_nine_its_total_proves() -> None:
    parsed = parse_mistral_scorecard_rows(without_cell(EIGHTEEN_TO_PAR, 1, 13), user_context=SCORED_TO_PAR)

    assert parsed.par_row == [5, 4, 3, 4, 4, 4, 3, 4, 5] + [None] * 9


def test_a_header_missing_its_last_cell_does_not_cost_the_card() -> None:
    parsed = parse_mistral_scorecard_rows(without_cell(EIGHTEEN_TO_PAR, 0, 21), user_context=SCORED_TO_PAR)

    assert parsed.score_row == [0, 1, 0, 0, 2, 0, 1, 0, 0, 0, 0, 1, 0, 0, 2, 0, 0, 0]


def test_a_short_row_is_not_read_as_putts_when_no_row_order_is_given() -> None:
    card = "\n".join(EIGHTEEN_TO_PAR.splitlines()[:3] + EIGHTEEN_TO_PAR.splitlines()[4:])
    context = "my name is D. scores written to par."

    assert parse_mistral_scorecard_rows(card, user_context=context).putts_row == [2] * 18
    assert parse_mistral_scorecard_rows(without_cell(card, 3, 4), user_context=context).putts_row == []


def test_split_halves_with_different_player_row_counts_refuse_ordinal_pairing() -> None:
    uneven = SPLIT_WITH_UNLABELED_BACK_PAR + "\n|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  |  |"
    parsed = parse_mistral_scorecard_rows(
        uneven,
        user_context="my name is G. scores written to par. name on shots to green row. row order: shots to green, putts, score.",
    )

    assert any("3 vs 4 player rows; ordinal pairing refused" in line for line in parsed.diagnostics)


def test_a_short_row_does_not_move_its_table_to_the_other_nine() -> None:
    front, back = SPLIT_WITH_UNLABELED_BACK_PAR.split("\n\n")
    header, rows = back.split("\n", 1)

    sections = split_sections(f"{front}\n\n{header}\n\n{without_cell(rows, 3, 4)}".splitlines())

    assert sections is not None
    assert [len(lines) for lines, _, _ in sections] == [5, 5]


def test_the_back_nine_is_not_found_by_its_distance_from_the_header_when_a_row_is_short() -> None:
    uneven = SPLIT_WITH_UNLABELED_BACK_PAR + "\n|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |  |  |"
    context = "my name is G. scores written to par. name on shots to green row. row order: shots to green, putts, score."

    assert parse_mistral_scorecard_rows(uneven, user_context=context).score_row != []
    assert parse_mistral_scorecard_rows(without_cell(uneven, 7, 4), user_context=context).score_row == []


TWO_GOLFERS = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|  | 4 | 5 | 4 | 5 | 4 | 5 | 4 | 5 | 4 |
|  | 6 | 7 | 6 | 7 | 6 | 7 | 6 | 7 | 6 |
""".strip()


def test_a_golfer_whose_row_is_short_still_counts_as_a_player() -> None:
    card = without_cell(TWO_GOLFERS, 1, 3)

    chosen = parse_mistral_scorecard_rows(card, user_context="no putts recorded. I am player 2")
    named = parse_mistral_scorecard_rows(card, user_context="my name is Ann. no putts recorded")

    assert chosen.score_row[:9] == [6, 7, 6, 7, 6, 7, 6, 7, 6]
    assert named.score_row == []


ONE_UNLABELED_BLOCK = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| Par | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| G | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  | 0 | 1 | 0 | 1 | 0 | 1 | 0 | 1 | 0 |
| Handicap | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| 0 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 | 3 |
|  | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
|  | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
""".strip()


def test_missing_name_uses_the_only_unlabeled_player_block_and_says_so() -> None:
    parsed = parse_mistral_scorecard_rows(ONE_UNLABELED_BLOCK, user_context=TO_PAR_CONTEXT)

    assert parsed.player_row_found is False
    assert parsed.score_row[:9] == [1] * 9
    assert parsed.shots_to_green_row[:9] == [3] * 9
    assert any("missing-name fallback: used the only unlabeled player block" in line for line in parsed.diagnostics)


def test_missing_name_with_two_unlabeled_blocks_is_refused() -> None:
    two = ONE_UNLABELED_BLOCK.replace("| G | 2", "|  | 2", 1)
    parsed = parse_mistral_scorecard_rows(two, user_context=TO_PAR_CONTEXT)

    assert parsed.score_row == []
    assert any("fallback refused: 2 unlabeled player block(s)" in line for line in parsed.diagnostics)
    assert parsed.warnings == ["Could not detect player score row"]
    assert parsed.player_choices == 2


TWO_UNLABELED_PLAYERS = ONE_UNLABELED_BLOCK.replace("| G | 2", "|  | 2", 1).replace("| 0 | 3", "|  | 3", 1)
PLAYER_CONTEXT = "scores written to par. name on {row} row. row order: shots to green, putts, score"


@pytest.mark.parametrize("name_row", ["shots to green", "putts", "score"])
def test_a_chosen_player_reads_their_block_whichever_row_holds_the_name(name_row) -> None:
    context = PLAYER_CONTEXT.format(row=name_row)

    second = parse_mistral_scorecard_rows(TWO_UNLABELED_PLAYERS, user_context=as_chosen_player(context, 2))
    first = parse_mistral_scorecard_rows(TWO_UNLABELED_PLAYERS, user_context=as_chosen_player(context, 1))

    assert (second.shots_to_green_row[:9], second.putts_row[:9], second.score_row[:9]) == ([3] * 9, [1] * 9, [1] * 9)
    assert (first.shots_to_green_row[:9], first.putts_row[:9], first.score_row[:9]) == ([2] * 9, [2] * 9, [0, 1] * 4 + [0])
    assert second.player_choices == first.player_choices == 0


def test_a_chosen_player_on_split_tables_reads_both_nines_by_their_place() -> None:
    nameless = parse_mistral_scorecard_rows(BLUE_ROCK_SPLIT, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(BLUE_ROCK_SPLIT, user_context=as_chosen_player("no putts recorded", 2))

    assert (nameless.score_row, nameless.player_choices) == ([], 4)
    assert second.score_row == [4, 4, 4, 5, 6, 4, 7, 3, 4, 4, 4, 4, 4, 5, 6, 6, 5, 7]


def _card_row(label: str, values) -> str:
    return "| " + " | ".join([label, *("" if v is None else str(v) for v in values)]) + " |"


NINE_COLUMNS_ONE_BLANK = "\n".join([
    _card_row("HOLE", range(1, 10)),
    _card_row("PAR", [4] * 9),
    _card_row("", [5] * 8 + [None]),
    _card_row("", [6] * 9),
])

TWO_PLAYERS_SPLIT = "\n".join([
    _card_row("HOLE", [*range(1, 10), "OUT"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("", [5] * 9 + [45]),
    _card_row("", [6] * 9 + [54]),
    "",
    _card_row("HOLE", [*range(10, 19), "IN"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("", [4] * 9 + [36]),
    _card_row("", [3] * 9 + [27]),
])


def test_a_chosen_player_with_a_blank_keeps_their_own_row_and_the_blank() -> None:
    first = parse_mistral_scorecard_rows(NINE_COLUMNS_ONE_BLANK, user_context=as_chosen_player("no putts recorded", 1))
    second = parse_mistral_scorecard_rows(NINE_COLUMNS_ONE_BLANK, user_context=as_chosen_player("no putts recorded", 2))

    assert first.score_row[:9] == [5] * 8 + [None]
    assert second.score_row[:9] == [6] * 9


def test_a_chosen_row_the_reader_cannot_use_is_refused_never_swapped_for_another() -> None:
    dated = NINE_COLUMNS_ONE_BLANK.replace(_card_row("", [5] * 8 + [None]), _card_row("6/12", [5] * 9))
    parsed = parse_mistral_scorecard_rows(dated, user_context=as_chosen_player("no putts recorded", 1))

    assert (parsed.score_row, parsed.warnings) == ([], ["Could not read the chosen player's row"])


def test_a_split_card_counts_its_players_not_its_halves_and_refuses_a_player_past_them() -> None:
    nameless = parse_mistral_scorecard_rows(TWO_PLAYERS_SPLIT, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(TWO_PLAYERS_SPLIT, user_context=as_chosen_player("no putts recorded", 2))
    third = parse_mistral_scorecard_rows(TWO_PLAYERS_SPLIT, user_context=as_chosen_player("no putts recorded", 3))

    assert (nameless.score_row, nameless.player_choices) == ([], 2)
    assert second.score_row == [6] * 9 + [3] * 9
    assert (third.score_row, third.player_choices) == ([], 0)


@pytest.mark.parametrize(("user_context", "choices", "warning"), [
    (PLAYER_CONTEXT.format(row="score"), 2, "Choose which player you are"),
    (as_chosen_player(PLAYER_CONTEXT.format(row="score"), 0), 2, "Choose which player you are"),
    (as_chosen_player(PLAYER_CONTEXT.format(row="score"), 3), 0, "Could not read the chosen player's row"),
    (as_chosen_player("my name is G. " + PLAYER_CONTEXT.format(row="score"), 3), 0, "Could not read the chosen player's row"),
])
def test_no_player_is_read_without_a_choice_among_several(user_context, choices, warning) -> None:
    parsed = parse_mistral_scorecard_rows(TWO_UNLABELED_PLAYERS, user_context=user_context)

    assert (parsed.score_row, parsed.player_choices, parsed.warnings) == ([], choices, [warning])


def _nine_hole_card(*rows) -> str:
    return "\n".join([_card_row("HOLE", range(1, 10)), _card_row("PAR", [4] * 9), *(_card_row(*row) for row in rows)])


NAMED_GOLFERS_WITH_PUTTS_ROWS = _nine_hole_card(("Sam", [5] * 9), ("", [2] * 9), ("Tucker", [4] * 9), ("", [1] * 9))


def test_named_golfers_set_the_rows_per_player_when_the_form_leaves_out_their_putts() -> None:
    nameless = parse_mistral_scorecard_rows(NAMED_GOLFERS_WITH_PUTTS_ROWS, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(
        NAMED_GOLFERS_WITH_PUTTS_ROWS, user_context=as_chosen_player("no putts recorded", 2)
    )

    assert (nameless.score_row, nameless.player_choices) == ([], 2)
    assert second.score_row[:9] == [4] * 9


def test_a_labeled_stat_row_is_never_a_player() -> None:
    card = _nine_hole_card(("Sam", [5] * 9), ("Putts", [2] * 9))

    parsed = parse_mistral_scorecard_rows(card, user_context="no putts recorded")

    assert (parsed.score_row[:9], parsed.player_choices) == ([5] * 9, 0)


def test_players_are_not_numbered_when_the_card_and_the_form_disagree_on_their_rows() -> None:
    uneven = _nine_hole_card(("D", [3] * 9), ("", [2] * 9), ("", [1] * 9), ("G", [2] * 9), ("", [2] * 9))
    context = "scores written to par. name on shots to green row. row order: shots to green, putts, score"

    nameless = parse_mistral_scorecard_rows(uneven, user_context=context)
    chosen = parse_mistral_scorecard_rows(uneven, user_context=as_chosen_player(context, 2))

    assert (nameless.score_row, nameless.player_choices, nameless.several_players) == ([], 0, True)
    assert (chosen.score_row, chosen.warnings) == ([], ["Could not read the chosen player's row"])


def test_players_are_not_numbered_when_names_fall_off_the_forms_rows() -> None:
    card = _nine_hole_card(("Tom", [5] * 9), ("", [2] * 9), ("", [6] * 9), ("Ann", [4] * 9))
    context = "name on score row. row order: score, putts"

    nameless = parse_mistral_scorecard_rows(card, user_context=context)
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player(context, 2))

    assert (nameless.player_choices, nameless.several_players) == (0, True)
    assert second.score_row == []


def test_a_golfer_who_left_holes_blank_keeps_their_number() -> None:
    card = _nine_hole_card(("", [5] * 9), ("", [6, None, None, None, 6, 6, 6, 6, 6]), ("", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    third = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 3))
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 2))

    assert nameless.player_choices == 3
    assert third.score_row[:9] == [7] * 9
    assert second.score_row[:9] == [6, None, None, None, 6, 6, 6, 6, 6]


def test_a_row_too_sparse_to_count_among_the_players_stops_the_numbering() -> None:
    card = _nine_hole_card(("", [5] * 9), ("", [6, 6, 6, None, None, None, None, None, None]), ("", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 2))

    assert (nameless.score_row, nameless.player_choices, nameless.several_players) == ([], 0, True)
    assert second.score_row == []


def test_a_partly_scored_golfer_above_the_players_stops_the_numbering() -> None:
    card = _nine_hole_card(("", [4, 5, 4, None, None, None, None, None, None]), ("", [5] * 9), ("", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    first = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 1))

    assert (nameless.score_row, nameless.player_choices, nameless.several_players) == ([], 0, True)
    assert first.score_row == []


def test_card_text_above_the_hole_row_does_not_stop_the_numbering() -> None:
    card = "\n".join([_card_row("Date:", ["Scorer:"]), _card_row("Tee recommendation", [0]), _nine_hole_card(("", [5] * 9), ("", [7] * 9))])

    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 2))

    assert parse_mistral_scorecard_rows(card, user_context="no putts recorded").player_choices == 2
    assert second.score_row[:9] == [7] * 9


def test_a_named_golfer_with_no_scores_among_the_players_stops_the_numbering() -> None:
    card = _nine_hole_card(("Sam", [5] * 9), ("Pat", [None] * 9), ("Tucker", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 2))

    assert (nameless.score_row, nameless.player_choices, nameless.several_players) == ([], 0, True)
    assert second.score_row == []


def test_empty_rows_below_the_players_are_not_players() -> None:
    card = _nine_hole_card(("Sam", [5] * 9), ("Tucker", [7] * 9), ("", [None] * 9), ("", [None] * 9))

    parsed = parse_mistral_scorecard_rows(card, user_context="no putts recorded")

    assert parsed.player_choices == 2


SPLIT_CARD_PUTTS_ABOVE_IN_THE_BACK = "\n".join([
    _card_row("HOLE", [*range(1, 10), "OUT"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("Sam", [5] * 9 + [45]),
    _card_row("Putts", [2] * 9 + [18]),
    _card_row("Tucker", [7] * 9 + [63]),
    _card_row("Putts", [1] * 9 + [9]),
    "",
    _card_row("HOLE", [*range(10, 19), "IN"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("Putts", [2] * 9 + [18]),
    _card_row("Sam", [5] * 9 + [45]),
    _card_row("Putts", [1] * 9 + [9]),
    _card_row("Tucker", [6] * 9 + [54]),
])
SCORE_THEN_PUTTS = "name on score row. row order: score, putts"


def test_a_split_card_whose_tables_lay_out_their_rows_differently_is_not_numbered() -> None:
    nameless = parse_mistral_scorecard_rows(SPLIT_CARD_PUTTS_ABOVE_IN_THE_BACK, user_context=SCORE_THEN_PUTTS)
    second = parse_mistral_scorecard_rows(
        SPLIT_CARD_PUTTS_ABOVE_IN_THE_BACK, user_context=as_chosen_player(SCORE_THEN_PUTTS, 2)
    )

    assert (nameless.player_choices, nameless.several_players) == (0, True)
    assert second.score_row == []


@pytest.mark.parametrize("label", ["Pat", ""])
@pytest.mark.parametrize(("strokes", "read"), [
    ([4, 5, 6, 3, 7, 8, 2, 10, 9], [4, 5, 6, 3, 7, 8, 2, 10, 9]),
    ([4, 5, 6, 7, 8, 3, 9, 16, 2], [4, 5, 6, 7, 8, 3, 9, None, 2]),
])
def test_a_golfers_row_of_all_different_strokes_is_still_a_player(label, strokes, read) -> None:
    card = _nine_hole_card(("Sam", [5] * 9), (label, strokes), ("Tucker", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 2))

    assert nameless.player_choices == 3
    assert second.score_row[:9] == read


@pytest.mark.parametrize("label", ["", "LANDICAP"])
def test_a_stroke_index_row_above_the_players_is_not_a_player(label) -> None:
    card = _nine_hole_card((label, [9, 3, 17, 5, 1, 11, 13, 15, 7]), ("", [5] * 9), ("", [7] * 9))

    parsed = parse_mistral_scorecard_rows(card, user_context="no putts recorded")

    assert parsed.player_choices == 2


SCORE_AND_PUTTS_NINE = "row order: score, putts. 9 holes played"


def test_a_row_the_form_calls_putts_that_cannot_be_putts_is_another_player() -> None:
    card = _nine_hole_card(("", [5] * 9), ("", [7] * 9))

    nameless = parse_mistral_scorecard_rows(card, user_context=SCORE_AND_PUTTS_NINE)
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player(SCORE_AND_PUTTS_NINE, 2))

    assert (nameless.score_row, nameless.player_choices) == ([], 2)
    assert second.score_row[:9] == [7] * 9


def test_one_golfers_score_and_putts_rows_stay_one_player() -> None:
    card = _nine_hole_card(("", [5] * 9), ("", [2] * 9))

    parsed = parse_mistral_scorecard_rows(card, user_context=SCORE_AND_PUTTS_NINE)

    assert (parsed.score_row[:9], parsed.putts_row[:9], parsed.player_choices) == ([5] * 9, [2] * 9, 0)


def test_a_split_card_whose_back_table_has_no_putts_where_the_front_has_them_is_not_numbered() -> None:
    context = "name on score row. row order: score, putts"
    card = "\n".join([
        _card_row("HOLE", [*range(1, 10), "OUT"]), _card_row("PAR", [4] * 9 + [36]),
        _card_row("", [5] * 9 + [45]), _card_row("", [2] * 9 + [18]),
        _card_row("", [6] * 9 + [54]), _card_row("", [1] * 9 + [9]),
        "",
        _card_row("HOLE", [*range(10, 19), "IN"]), _card_row("PAR", [4] * 9 + [36]),
        _card_row("", [5] * 9 + [45]), _card_row("", [7] * 9 + [63]),
        _card_row("", [6] * 9 + [54]), _card_row("", [8] * 9 + [72]),
    ])

    nameless = parse_mistral_scorecard_rows(card, user_context=context)
    second = parse_mistral_scorecard_rows(card, user_context=as_chosen_player(context, 2))

    assert (nameless.player_choices, nameless.several_players) == (0, True)
    assert second.score_row == []


SPLIT_CARD_SPARSE_BACK_ROW = "\n".join([
    _card_row("HOLE", [*range(1, 10), "OUT"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("", [5] * 9 + [45]),
    _card_row("", [6] * 9 + [54]),
    "",
    _card_row("HOLE", [*range(10, 19), "IN"]),
    _card_row("PAR", [4] * 9 + [36]),
    _card_row("", [4, None, None, None, 4, 4, 4, 4, 4, None]),
    _card_row("", [3] * 9 + [27]),
])


def test_a_chosen_players_back_nine_is_their_own_row_even_when_it_has_blanks() -> None:
    first = parse_mistral_scorecard_rows(
        SPLIT_CARD_SPARSE_BACK_ROW, user_context=as_chosen_player("no putts recorded", 1)
    )

    assert first.score_row == [5] * 9 + [4, None, None, None, 4, 4, 4, 4, 4]


def test_a_chosen_player_is_refused_when_the_back_table_has_other_players() -> None:
    card = SPLIT_CARD_SPARSE_BACK_ROW.replace(
        _card_row("", [4, None, None, None, 4, 4, 4, 4, 4, None]), _card_row("", [4] * 9 + [36])
    ) + "\n" + _card_row("", [2] * 9 + [18])

    nameless = parse_mistral_scorecard_rows(card, user_context="no putts recorded")
    first = parse_mistral_scorecard_rows(card, user_context=as_chosen_player("no putts recorded", 1))

    assert (nameless.player_choices, nameless.several_players) == (0, True)
    assert first.score_row == []


def test_single_letter_name_matches_a_border_stroke_misread() -> None:
    parsed = parse_mistral_scorecard_rows(
        NAME_IN_SECOND_CELL.replace("| d |", "| ID |"), user_context=TO_PAR_CONTEXT
    )

    assert parsed.player_row_found is True
    assert parsed.score_row[:9] == [0, 1, 0, 1, 0, 1, 0, 1, 0]


HEADERLESS_HOLES = "Hole " + " ".join(str(n) for n in range(1, 19))
HEADERLESS_PAR = "Par 4 4 3 5 4 4 3 5 4 4 4 3 5 4 4 3 5 4"
SHOTS = [2, 2, 1, 3, 2, 2, 1, 3, 2, 2, 2, 1, 3, 2, 2, 1, 3, 2]
PUTTS = [2, 1, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2]
TO_PAR = [0, -1, 0, 0, 0, 0, 0, -1, 0, 0, 0, 0, 0, -1, 0, 0, 0, 0]
STROKES = [4, 3, 3, 5, 4, 4, 3, 4, 4, 4, 4, 3, 5, 3, 4, 3, 5, 4]


def _row(values, label=""):
    return " ".join([label, *map(str, values)]).strip()


def _headerless(*rows):
    return "\n".join([HEADERLESS_HOLES, HEADERLESS_PAR, *rows]) + "\n"


def test_a_card_without_table_structure_maps_rows_by_the_named_row_and_row_order():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(SHOTS, "G"), _row(PUTTS), _row(TO_PAR)),
        user_context="my name is G. scores written to par. name on shots to green row. "
        "row order: shots to green, putts, score.",
    )

    assert (parsed.shots_to_green_row, parsed.putts_row, parsed.score_row) == (SHOTS, PUTTS, TO_PAR)
    assert parsed.score_to_par_hint is True and parsed.player_row_found is True


def test_the_named_row_can_sit_above_or_below_the_other_rows():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(STROKES, "T"), _row(SHOTS), _row(PUTTS)),
        user_context="my name is T. name on score row. row order: score, shots to green, putts.",
    )

    assert (parsed.score_row, parsed.shots_to_green_row, parsed.putts_row) == (STROKES, SHOTS, PUTTS)


def test_a_named_row_missing_from_the_row_order_is_reported_not_guessed():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(SHOTS, "G"), _row(STROKES)),
        user_context="my name is G. name on putts row. row order: shots to green, score.",
    )

    assert parsed.score_row == parsed.putts_row == []
    assert any("missing from row order" in warning for warning in parsed.warnings)


def test_first_second_third_row_wording_reads_shots_putts_then_score():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(SHOTS, "G"), _row(PUTTS), _row(TO_PAR)),
        user_context="my name is G. scores written to par. the first row is shots to green, "
        "the second row is putts, the third row is the final score.",
    )

    assert (parsed.shots_to_green_row, parsed.putts_row, parsed.score_row) == (SHOTS, PUTTS, TO_PAR)


def test_a_single_row_card_reads_only_the_score():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(STROKES, "G"), _row(PUTTS)),
        user_context="my name is G. single row.",
    )

    assert parsed.score_row == STROKES
    assert parsed.putts_row == parsed.shots_to_green_row == []


@pytest.mark.xfail(
    strict=True,
    reason="Known parser bug: the GIR detector counts the 1 in -1, so a to-par row of 0/1/-1 reads as GIR marks "
    "and the remap is skipped; the shots row comes back as the score. Fix through parser-eval.",
)
def test_without_hints_a_shots_row_followed_by_a_to_par_row_is_remapped():
    parsed = parse_mistral_scorecard_rows(
        _headerless(_row(SHOTS, "G"), _row(PUTTS), _row(TO_PAR)), user_context="my name is G."
    )

    assert (parsed.shots_to_green_row, parsed.putts_row, parsed.score_row) == (SHOTS, PUTTS, TO_PAR)
    assert parsed.score_to_par_hint is True
    assert any("Row remap applied" in warning for warning in parsed.warnings)
