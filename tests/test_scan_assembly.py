from pathlib import Path

import pytest

from api.messages import SCAN_REVIEW_NOTES
from models import Course, Hole, Tee
from services.mistral_scorecard_parser import ParsedScorecardRows, ParsedTeeRow, parse_mistral_scorecard_rows
from services.scan_assembly import (
    ScanNote, ScanNoteKind, assemble_scan, confidence_level, scan_confidence, score_breakdown_rows_are_trusted,
)


def worked_out(hole):
    return SCAN_REVIEW_NOTES["worked_out"].format(hole=hole)


def review_notes(assembly):
    return assembly.warnings + [SCAN_REVIEW_NOTES[n.kind].format(hole=n.hole) for n in assembly.notes]


@pytest.mark.parametrize(
    ("score", "expected"),
    [(0.9, "high"), (0.7, "medium"), (0.5, "low"), (0.1, "very_low")],
)
def test_confidence_level_maps_score(score, expected):
    assert confidence_level(score) == expected


def test_confidence_payload_scores_complete_and_missing_holes():
    payload = scan_confidence(
        [
            {"hole_number": 1, "strokes": 4, "putts": 2, "green_in_regulation": True},
            {"hole_number": 2, "strokes": None, "putts": None, "green_in_regulation": None},
        ],
        [],
        round_notes=["review"],
    )

    assert payload["overall"] == pytest.approx(0.48)
    assert (
        payload["hole_scores"][0]["fields"]["strokes"]["level"],
        payload["hole_scores"][1]["level"],
    ) == ("high", "very_low")


def test_confidence_payload_without_holes_has_zero_confidence():
    assert scan_confidence([], [], round_notes=["warning"])["overall"] == 0


def make_known_course_rows():
    course = Course(
        name="Pebble Beach",
        location="Monterey",
        holes=[
            Hole(number=1, par=4, handicap=1),
            Hole(number=2, par=3, handicap=18),
            Hole(number=3, par=None),
        ],
        tees=[
            Tee(
                color="Blue",
                slope_rating=125,
                course_rating=72,
                hole_yardages={1: 400},
            )
        ],
    )
    parsed = ParsedScorecardRows(
        score_row=[0, 20, 1],
        putts_row=[2, 11, 3],
        shots_to_green_row=[2, 0, 11],
        gir_row=[None, None, None],
        score_to_par_hint=True,
        warnings=["existing warning"],
    )
    assembly = assemble_scan(parsed, course=course, to_par_scoring=None)
    return assembly.round, review_notes(assembly)


def test_known_course_round_preserves_course_metadata():
    payload, _ = make_known_course_rows()

    assert payload["course"]["name"] == "Pebble Beach"
    assert payload["course"]["tees"][0]["hole_yardages"] == {"1": 400}


def test_known_course_round_guards_invalid_scores():
    payload, _ = make_known_course_rows()

    assert (
        payload["hole_scores"][0]["strokes"],
        payload["hole_scores"][0]["green_in_regulation"],
    ) == (4, True)
    assert (
        payload["hole_scores"][1]["strokes"],
        payload["hole_scores"][1]["putts"],
    ) == (None, None)
    assert (
        payload["hole_scores"][2]["strokes"],
        payload["hole_scores"][2]["shots_to_green"],
    ) == (None, None)


def test_known_course_round_preserves_and_adds_warnings():
    _, warnings = make_known_course_rows()

    assert "existing warning" in warnings
    assert any("without known par" in warning for warning in warnings)


def test_build_round_works_out_greens_from_strokes_and_putts_without_a_shots_row():
    parsed = ParsedScorecardRows(
        par_row=[4, 4, 3, 5],
        score_row=[4, 6, 3, None],
        putts_row=[2, 2, None, 2],
        gir_row=[None, None, None, False],
    )

    payload = assemble_scan(parsed, course=None, to_par_scoring=False).round

    greens = [hole["green_in_regulation"] for hole in payload["hole_scores"][:4]]
    assert greens == [True, False, None, False]


def make_unknown_course_rows():
    parsed = ParsedScorecardRows(
        par_row=[4] * 9 + [7],
        handicap_row=list(range(1, 11)),
        tee_rows=[ParsedTeeRow(label="Gold", yardages=[400, None, 180])],
        score_row=[4, None, 2],
        putts_row=[5, 2, 1],
        shots_to_green_row=[2, 2, 2],
    )
    assembly = assemble_scan(parsed, course=None, to_par_scoring=False)
    return assembly.round, review_notes(assembly)


def test_unknown_course_round_builds_ocr_course_metadata():
    payload, _ = make_unknown_course_rows()

    assert (payload["course"]["name"], payload["course"]["par"]) == (None, None)
    assert payload["course"]["holes"][9]["par"] is None
    assert payload["course"]["tees"][0]["hole_yardages"] == {"1": 400, "3": 180}


def test_unknown_course_round_warns_about_invalid_scores():
    payload, warnings = make_unknown_course_rows()

    assert payload["hole_scores"][0]["putts"] is None
    assert any("putts exceed strokes" in warning for warning in warnings)
    assert any("strokes missing" in warning for warning in warnings)


def build_score_breakdown_rows(*, scores=None, putts=None, shots=None, pars=None):
    parsed = ParsedScorecardRows(
        score_row=scores if scores is not None else [4] * 18,
        putts_row=putts if putts is not None else [2] * 18,
        shots_to_green_row=shots if shots is not None else [2] * 18,
        par_row=pars if pars is not None else [4] * 18,
    )
    assembly = assemble_scan(
        parsed,
        course=None,
        to_par_scoring=False,
    )
    return assembly.round, review_notes(assembly)


def test_score_breakdown_recovers_one_missing_auxiliary_value_in_each_direction():
    putts = [2] * 18
    shots = [2] * 18
    putts[0] = None
    shots[1] = None

    payload, warnings = build_score_breakdown_rows(putts=putts, shots=shots)

    assert payload["hole_scores"][0]["putts"] == 2
    assert payload["hole_scores"][1]["shots_to_green"] == 2
    assert [w for w in warnings if w.startswith(("Hole 1 ", "Hole 2 "))] == [worked_out(1), worked_out(2)]


def test_score_breakdown_rejects_and_recovers_auxiliary_values_above_strokes():
    putts = [2] * 18
    shots = [2] * 18
    putts[0] = 9
    shots[0] = 1
    putts[1] = 1
    shots[1] = 9

    payload, warnings = build_score_breakdown_rows(putts=putts, shots=shots)

    assert payload["hole_scores"][0]["putts"] == 3
    assert payload["hole_scores"][1]["shots_to_green"] == 3
    assert [w for w in warnings if w.startswith(("Hole 1 ", "Hole 2 "))] == [worked_out(1), worked_out(2)]


def test_score_breakdown_allows_recovered_zero_putts_but_not_zero_shots():
    putts = [2] * 18
    shots = [2] * 18
    putts[0] = None
    shots[0] = 4
    putts[1] = 4
    shots[1] = None

    payload, _ = build_score_breakdown_rows(putts=putts, shots=shots)

    assert payload["hole_scores"][0]["putts"] == 0
    assert payload["hole_scores"][1]["shots_to_green"] is None


@pytest.mark.parametrize(("evidence_holes", "expected_putts"), [(8, None), (9, 2)])
def test_score_breakdown_recovery_requires_nine_consistent_holes(
    evidence_holes,
    expected_putts,
):
    scores = [None] * 18
    putts = [None] * 18
    shots = [None] * 18
    for index in range(evidence_holes):
        scores[index] = 4
        putts[index] = 2
        shots[index] = 2
    scores[17] = 4
    shots[17] = 2

    payload, _ = build_score_breakdown_rows(scores=scores, putts=putts, shots=shots)

    assert payload["hole_scores"][17]["putts"] == expected_putts


def test_score_breakdown_conflict_disables_recovery_and_never_rewrites_strokes():
    putts = [2] * 18
    shots = [2] * 18
    shots[0] = 1
    putts[1] = None

    payload, warnings = build_score_breakdown_rows(putts=putts, shots=shots)

    assert payload["hole_scores"][0] == {
        "hole_number": 1,
        "strokes": 4,
        "putts": 2,
        "shots_to_green": 1,
        "fairway_hit": None,
        "green_in_regulation": True,
        "calculated": [],
    }
    assert payload["hole_scores"][1]["putts"] is None
    assert "Hole 1 score breakdown conflicts with total strokes" in warnings


def test_score_breakdown_derives_gir_from_recovered_shots_value():
    putts = [2] * 18
    shots = [2] * 18
    putts[0] = 1
    shots[0] = 9
    pars = [5] + [4] * 17

    payload, _ = build_score_breakdown_rows(putts=putts, shots=shots, pars=pars)

    assert payload["hole_scores"][0]["shots_to_green"] == 3
    assert payload["hole_scores"][0]["green_in_regulation"] is True


def test_half_moon_bay_t_score_breakdown_regression():
    scores = [5, 5, 3, 6, 5, 5, 4, 6, 4, 5, 5, 5, 4, 6, 4, 4, 3, 6]
    putts = [2, 1, 2, 2, 2, 3, 3, 2, None, 2, 2, 2, 2, 1, 1, 2, 2, 2]
    shots = [3, 4, 1, 4, 3, 2, 1, 4, 2, 3, 3, 3, 2, 9, 3, 2, 1, 4]

    payload, warnings = build_score_breakdown_rows(
        scores=scores,
        putts=putts,
        shots=shots,
    )

    assert payload["hole_scores"][8]["putts"] == 2
    assert payload["hole_scores"][13]["shots_to_green"] == 5
    assert [w for w in warnings if w.startswith(("Hole 9 ", "Hole 14 "))] == [worked_out(9), worked_out(14)]


SAMPLE_2D = """
| HOLE | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
| Handicap | 3 | 9 | 17 | 15 | 1 | 11 | 13 | 5 | 7 |
| G | 1 | 1 | 0 | 0 | 1 | 1 | 0 | 0 | 1 |
|  | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
|  | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| Par | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
""".strip()


def test_suppressed_putts_still_keep_internal_rows_for_disambiguation() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE_2D,
        user_context="my name is G. scores written to par. no putts recorded.",
    )

    assert parsed.putts_row == []
    assert parsed.raw_putts_row[:9] == [2, 2, 2, 2, 2, 2, 2, 2, 2]
    assert parsed.raw_shots_to_green_row[:9] == [1, 1, 1, 1, 1, 1, 1, 1, 1]


def test_to_par_plus_one_is_flipped_to_birdie_using_internal_rows() -> None:
    parsed = parse_mistral_scorecard_rows(
        SAMPLE_2D,
        user_context=(
            "my name is G. scores written to par. no putts recorded. "
            "name on score row. row order: score, putts, shots to green"
        ),
    )

    assembly = assemble_scan(
        parsed,
        course=None,
        to_par_scoring=None,
    )
    round_payload, fields = assembly.round, review_notes(assembly)

    assert round_payload["hole_scores"][0]["strokes"] == 3
    assert any("score sign corrected" in f for f in fields)


def test_untrusted_auxiliary_rows_do_not_flip_valid_plus_one() -> None:
    parsed = ParsedScorecardRows(
        par_row=[4],
        score_row=[1],
        score_to_par_hint=True,
        raw_putts_row=[1],
        raw_shots_to_green_row=[2],
    )

    assembly = assemble_scan(
        parsed,
        course=None,
        to_par_scoring=None,
    )
    round_payload, fields = assembly.round, review_notes(assembly)

    assert round_payload["hole_scores"][0]["strokes"] == 5
    assert not any("score sign corrected" in field for field in fields)


def birdie_strokes(**rows) -> list:
    parsed = ParsedScorecardRows(
        par_row=[4] * 18, score_row=[1, 0, 0, 1, 0, 0, 0, 0, 0] * 2, score_to_par_hint=True, **rows,
    )
    holes = assemble_scan(parsed, course=None, to_par_scoring=None).round["hole_scores"]
    return [holes[index]["strokes"] for index in (0, 3, 9, 12)]


def test_a_nine_that_lost_its_putts_does_not_cost_the_other_nine_its_birdies():
    assert birdie_strokes(
        shots_to_green_row=[1, 2, 2, 3, 2, 2, 2, 2, 2] * 2, putts_row=[None] * 9 + [2] * 9,
    ) == [5, 5, 3, 5]


def test_a_shifted_shots_row_does_not_turn_bogeys_into_birdies():
    shifted = [2, 1, 3, 1, 3, 1, 3, 1, 3]
    assert birdie_strokes(shots_to_green_row=shifted * 2, putts_row=[2] * 18) == [5, 5, 5, 5]


def test_rows_the_golfer_did_not_describe_only_sign_a_birdie_when_every_hole_adds_up():
    shots = [1, 2, 2, 3, 2, 2, 2, 2, 2] * 2
    assert birdie_strokes(raw_shots_to_green_row=shots, raw_putts_row=[2] * 17 + [3]) == [3, 5, 5, 5]


def test_a_worked_out_score_does_not_help_the_shots_and_putts_earn_trust():
    holes = [{"hole_number": hole, "strokes": 4, "putts": 2, "shots_to_green": 2} for hole in range(1, 10)]

    assert score_breakdown_rows_are_trusted(holes, {}) is True
    assert score_breakdown_rows_are_trusted(holes, {9: ["strokes"]}) is False


def test_a_worked_out_score_on_a_back_nine_card_is_flagged_on_the_printed_hole():
    parsed = ParsedScorecardRows(
        hole_numbers=list(range(10, 19)), nine_holes_played=True, score_row=[4] * 9 + [None] * 9,
        shots_to_green_row=[2] * 9 + [None] * 9, putts_row=[2] * 9 + [None] * 9,
        calculated_row=[None, ["strokes"]] + [None] * 16,
    )

    assembly = assemble_scan(parsed, course=None, to_par_scoring=False)

    assert assembly.calculated == {11: ["strokes"]}
    assert assembly.notes == [ScanNote(ScanNoteKind.WORKED_OUT, 11)]


def _load_hmb_markdown() -> str:
    repo_root = Path(__file__).resolve().parents[1]
    raw = (repo_root / "raw_markdown_hmb.txt").read_text(encoding="utf-8")
    start = raw.find("| HOLE |")
    if start == -1:
        return raw.strip()
    end = raw.find("=== END ===", start)
    return raw[start:end if end != -1 else None].strip()


def test_half_moon_bay_score_only_keeps_hidden_rows_and_front9_strokes() -> None:
    markdown = _load_hmb_markdown()
    parsed = parse_mistral_scorecard_rows(
        markdown,
        user_context="my name is G. scores written to par. no putts recorded. name on score row.",
    )
    assembly = assemble_scan(
        parsed,
        course=None,
        to_par_scoring=None,
    )
    round_payload = assembly.round

    assert parsed.putts_row == []
    assert sum(v is not None for v in parsed.raw_putts_row) >= 9
    assert sum(v is not None for v in parsed.raw_shots_to_green_row) >= 9

    front9 = [h["strokes"] for h in round_payload["hole_scores"][:9]]
    assert front9 == [5, 3, 3, 5, 4, 3, 3, 5, 4]


@pytest.mark.parametrize("to_par", [False, True])
@pytest.mark.parametrize("strokes", [0, 1, 15, 16])
def test_misread_stroke_boundaries_keep_valid_values_and_report_invalid_ones(to_par, strokes):
    parsed = ParsedScorecardRows(par_row=[4], score_row=[strokes - 4 if to_par else strokes])
    result = assemble_scan(parsed, course=None, to_par_scoring=to_par)
    valid = 1 <= strokes <= 15
    assert result.round["hole_scores"][0]["strokes"] == (strokes if valid else None)
    assert (ScanNote(ScanNoteKind.STROKES_MISREAD, 1) in result.notes) is not valid
    assert ScanNote(ScanNoteKind.STROKES_MISSING, 1) not in result.notes


@pytest.mark.parametrize("pars, expected", [
    ([4] * 18, 72), ([4] * 9, None), ([None] * 9 + [4] * 9, None),
    ([4] * 17 + [None], None), ([4] * 17 + [7], None), ([], None),
])
def test_unknown_course_par_requires_every_hole(pars, expected):
    result = assemble_scan(ParsedScorecardRows(par_row=pars, score_row=[4] * 18), course=None, to_par_scoring=False)
    assert result.round["course"]["par"] == expected
    assert len(result.round["hole_scores"]) == 18


@pytest.mark.parametrize("total, numbers, expected", [
    (9, range(1, 10), range(1, 10)),
    (18, range(1, 19), range(1, 19)),
    (None, range(10, 19), range(1, 19)),
    (None, [2, 17], range(1, 19)),
])
def test_known_course_layout_uses_numbers_without_truncating_partial_rows(total, numbers, expected):
    course = Course(total_holes=total, holes=[Hole(number=n, par=3, handicap=n) for n in numbers])
    parsed = ParsedScorecardRows(par_row=[4] * 18, score_row=[1] * 18)
    result = assemble_scan(parsed, course=course, to_par_scoring=True)
    assert [h["hole_number"] for h in result.round["hole_scores"]] == list(expected)
    assert [h["strokes"] for h in result.round["hole_scores"]] == [4 if n in numbers else 5 for n in expected]
    assert [h.get("handicap") for h in result.round["course"]["holes"]] == [n if n in numbers else None for n in expected]


def test_known_course_missing_par_uses_only_valid_parsed_par():
    course = Course(total_holes=18, holes=[Hole(number=1), Hole(number=2, par=3), Hole(number=3)])
    result = assemble_scan(ParsedScorecardRows(par_row=[5, 4, 7], score_row=[0, 0, 0]), course=course, to_par_scoring=True)
    assert [h["par"] for h in result.round["course"]["holes"][:3]] == [5, 3, None]
    assert [h["strokes"] for h in result.round["hole_scores"][:3]] == [5, 3, None]


@pytest.mark.parametrize("note_kind", list(ScanNoteKind))
@pytest.mark.parametrize("strokes", [None, 4])
def test_only_stroke_issues_lower_confidence_on_the_affected_hole(note_kind, strokes):
    scores = [
        {"hole_number": 1, "strokes": strokes, "putts": 2, "green_in_regulation": True},
        {"hole_number": 2, "strokes": 4, "putts": 2, "green_in_regulation": True},
    ]
    notes = [ScanNote(note_kind, 1)]
    confidence = scan_confidence(scores, notes, round_notes=["parser warning"])
    doubts = (ScanNoteKind.BREAKDOWN_CONFLICT, ScanNoteKind.WORKED_OUT)
    expected = 0.2 if strokes is None else (0.7 if note_kind in doubts else 0.9)
    first, second = confidence["hole_scores"]
    assert first["fields"]["strokes"]["final_confidence"] == expected
    assert first["overall"] == min(expected, 0.85)
    assert first["fields"]["putts"]["final_confidence"] == 0.85
    assert first["fields"]["green_in_regulation"]["final_confidence"] == 0.8
    assert second["fields"]["strokes"]["level"] == "high"
    assert confidence["overall"] == pytest.approx((0.5 if strokes is None else 1.0) - 0.04)


BACK_PARS = [4, 4, 3, 5, 4, 4, 3, 5, 4]
BACK_STROKES = [5, 5, 4, 6, 5, 5, 4, 6, 5]


def played_holes(parsed: ParsedScorecardRows, course: Course | None = None) -> dict:
    hole_scores = assemble_scan(parsed, course=course, to_par_scoring=False).round["hole_scores"]
    return {h["hole_number"]: h["strokes"] for h in hole_scores}


def test_a_positional_read_of_a_printed_back_nine_is_aligned_to_holes_10_to_18_before_the_nine_is_chosen():
    parsed = ParsedScorecardRows(
        hole_numbers=list(range(10, 19)), par_row=BACK_PARS + [None] * 9, score_row=BACK_STROKES + [None] * 9,
        tee_rows=[ParsedTeeRow(label="Blue", yardages=[400] * 9 + [None] * 9)], nine_holes_played=True,
    )

    result = assemble_scan(parsed, course=None, to_par_scoring=False).round

    assert {h["hole_number"]: h["strokes"] for h in result["hole_scores"]} == dict(zip(range(10, 19), BACK_STROKES))
    assert [(h["number"], h["par"]) for h in result["course"]["holes"]] == list(zip(range(10, 19), BACK_PARS))
    assert result["course"]["tees"][0]["hole_yardages"] == {str(n): 400 for n in range(10, 19)}


def test_a_back_nine_card_read_from_plain_text_returns_holes_10_to_18():
    text = "\n".join([
        "Hole 10 11 12 13 14 15 16 17 18 In",
        "Par " + " ".join(map(str, BACK_PARS)) + " 36",
        "Tucker " + " ".join(map(str, BACK_STROKES)) + " 45",
    ])

    parsed = parse_mistral_scorecard_rows(text, user_context="my name is Tucker. no putts recorded. 9 holes played")

    assert parsed.extraction_mode == "positional"
    assert played_holes(parsed) == dict(zip(range(10, 19), BACK_STROKES))


def test_a_card_without_readable_hole_numbers_is_read_as_the_front_nine():
    text = "Tucker " + " ".join(map(str, BACK_STROKES)) + " 45"

    parsed = parse_mistral_scorecard_rows(text, user_context="my name is Tucker. no putts recorded. 9 holes played")

    assert parsed.hole_numbers == []
    assert played_holes(parsed) == dict(zip(range(1, 10), BACK_STROKES))


@pytest.mark.parametrize("front, back", [([4] * 9, [5] * 9), ([4] * 3 + [None] * 6, [None] * 6 + [5] * 3)])
def test_equal_scores_on_both_nines_leave_the_nine_unknown_instead_of_front(front, back):
    parsed = ParsedScorecardRows(score_row=front + back, nine_holes_played=True)
    nine_hole_course = Course(total_holes=9, holes=[Hole(number=n, par=4) for n in range(1, 10)])

    assert list(played_holes(parsed)) == list(range(1, 19))
    assert list(played_holes(parsed, nine_hole_course)) == list(range(1, 10))


def test_more_scores_on_one_nine_still_choose_that_nine():
    assert list(played_holes(ParsedScorecardRows(score_row=[None] * 10 + [5] * 8, nine_holes_played=True))) == list(
        range(10, 19)
    )
    assert list(played_holes(ParsedScorecardRows(score_row=[4] * 9 + [5] * 8, nine_holes_played=True))) == list(
        range(1, 10)
    )


def test_every_note_says_which_figure_on_the_hole_it_is_about():
    about = {kind: kind.field for kind in ScanNoteKind if kind.field != "strokes"}

    assert about == {
        ScanNoteKind.PUTTS_OUT_OF_RANGE: "putts",
        ScanNoteKind.PUTTS_EXCEED_STROKES: "putts",
        ScanNoteKind.SHOTS_OUT_OF_RANGE: "shots_to_green",
        ScanNoteKind.SHOTS_EXCEED_STROKES: "shots_to_green",
    }


@pytest.mark.parametrize(("ninth_score", "recovered_putts", "filled"), [(None, None, {9: ["strokes"]}), (4, 2, {10: ["putts"]})])
def test_a_score_filled_from_shots_and_putts_is_not_one_of_the_nine_holes_that_earn_the_rows_trust(
    ninth_score, recovered_putts, filled
):
    parsed = ParsedScorecardRows(
        score_row=[4] * 8 + [ninth_score] + [4] * 9,
        shots_to_green_row=[2] * 10 + [None] * 8,
        putts_row=[2] * 9 + [None] * 9,
    )

    assembly = assemble_scan(parsed, course=None, to_par_scoring=False)

    assert assembly.round["hole_scores"][9]["putts"] == recovered_putts
    assert assembly.calculated == filled


READ_YARDS = [300 + n for n in range(1, 19)]


@pytest.mark.parametrize(
    ("total_holes", "read", "yards", "indexes"),
    [
        (18, {}, {n: 300 + n for n in range(1, 19)}, {n: n for n in range(1, 19)}),
        (18, {"extraction_mode": "positional"}, {}, {}),
        (18, {"tee_rows": [{"label": "BLUE", "yardages": [3010, *READ_YARDS[1:]]}]},
         {n: 300 + n for n in range(2, 19)}, {n: n for n in range(1, 19)}),
        (18, {"handicap_row": [18, *range(2, 19)]}, {n: 300 + n for n in range(1, 19)}, {n: n for n in range(2, 18)}),
        (9, {"nine_holes_played": True, "score_row": [None] * 9 + [4] * 9}, {}, {}),
    ],
    ids=["read by column", "read by position", "yardage too long", "index printed twice", "not a hole of the course"],
)
def test_an_owned_course_takes_only_the_facts_the_card_is_sure_of(total_holes, read, yards, indexes):
    course = Course(name="Oak Links", user_id="user-1", total_holes=total_holes, tees=[Tee(color="Blue")])
    parsed = ParsedScorecardRows(**{
        "extraction_mode": "2d_column", "par_row": [4] * 18, "score_row": [4] * 18, "handicap_row": list(range(1, 19)),
        "tee_rows": [{"label": "BLUE", "yardages": READ_YARDS}],
    } | read)

    scanned = assemble_scan(parsed, course=course, to_par_scoring=False).round["course"]

    assert [(tee["color"], tee["hole_yardages"]) for tee in scanned["tees"]] == [
        ("Blue", {str(n): y for n, y in yards.items()})
    ]
    assert {hole["number"]: hole["handicap"] for hole in scanned["holes"] if "handicap" in hole} == indexes
