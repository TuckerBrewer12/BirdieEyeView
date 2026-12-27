import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from models.hole_layout import BACK_NINE, FRONT_NINE, FULL_ROUND
from scripts.quick_scan_eval import SUITE_MANIFEST_PATHS, load_cases
from services.mistral_ocr_service import MistralOCRService
from services.mistral_scorecard_parser import parse_mistral_scorecard_rows
from services.scan_assembly import ScanAssembly, assemble_scan

MISTRAL_FIXTURES = Path(__file__).parent / "integration" / "fixtures" / "mistral"
QUICK_CASES = {case.case_id: case for case in load_cases(SUITE_MANIFEST_PATHS["quick"])}
SCORE_CELLS = {
    "half_moon_bay_g": [(0, 7, hole if hole < 10 else hole + 2) for hole in FULL_ROUND],
    "half_moon_bay_t": [(0, 13, hole if hole < 10 else hole + 2) for hole in FULL_ROUND],
    "blue_rock_tucker": [(0, 5, hole) if hole < 10 else (1, 5, hole - 9) for hole in FULL_ROUND],
    "eagle_vines_tucker": [(2, 7, hole if hole < 10 else hole + 2) for hole in FULL_ROUND],
}


def read_after(case, damage: str, holes: tuple[int, ...]) -> ScanAssembly:
    capture = json.loads((MISTRAL_FIXTURES / f"{Path(case.image).stem}.json").read_text())
    for hole in holes:
        table, row, cell = SCORE_CELLS[case.case_id][hole - 1]
        damaged = capture["pages"][0]["tables"][table]
        soup = BeautifulSoup(damaged["content"], "html.parser")
        getattr(soup.find_all("tr")[row].find_all(["td", "th"])[cell], damage)()
        damaged["content"] = str(soup)
    parsed = parse_mistral_scorecard_rows(
        MistralOCRService.extract_markdown_text(capture), user_context=case.user_context
    )
    return assemble_scan(parsed, course=None, to_par_scoring=None)


def test_every_quick_case_has_its_score_cells():
    assert set(SCORE_CELLS) == set(QUICK_CASES)


ONE_HOLE = [(hole,) for hole in FULL_ROUND]
TWO_BLANKS = [(hole, nine[index - 3]) for nine in (FRONT_NINE, BACK_NINE) for index, hole in enumerate(nine)]
FOUR_BLANKS = [tuple(nine[index - n] for n in (0, 2, 4, 6)) for nine in (FRONT_NINE, BACK_NINE) for index in range(9)]


@pytest.mark.parametrize(("case_id", "damage", "trials", "kept"), [
    ("half_moon_bay_g", "decompose", ONE_HOLE, 324), ("half_moon_bay_t", "decompose", ONE_HOLE, 186),
    ("blue_rock_tucker", "decompose", ONE_HOLE, 162), ("eagle_vines_tucker", "decompose", ONE_HOLE, 162),
    ("half_moon_bay_g", "clear", ONE_HOLE, 307), ("half_moon_bay_t", "clear", ONE_HOLE, 297),
    ("blue_rock_tucker", "clear", ONE_HOLE, 298), ("eagle_vines_tucker", "clear", ONE_HOLE, 298),
    ("half_moon_bay_g", "clear", TWO_BLANKS, 292), ("half_moon_bay_t", "clear", TWO_BLANKS, 272),
    ("blue_rock_tucker", "clear", TWO_BLANKS, 274), ("eagle_vines_tucker", "clear", TWO_BLANKS, 274),
    ("half_moon_bay_g", "clear", FOUR_BLANKS, 268), ("half_moon_bay_t", "clear", FOUR_BLANKS, 246),
    ("blue_rock_tucker", "clear", FOUR_BLANKS, 232), ("eagle_vines_tucker", "clear", FOUR_BLANKS, 232),
])
def test_damaged_scores_never_move_another(case_id, damage, trials, kept):
    case = QUICK_CASES[case_id]
    kept_scores, wrong = 0, []
    for damaged in trials:
        read = read_after(case, damage, damaged)
        for score in read.round["hole_scores"]:
            hole, strokes = score["hole_number"], score["strokes"]
            kept_scores += strokes is not None
            if strokes not in (None, case.expected["strokes"][hole]) and hole not in read.calculated:
                wrong.append((damaged, hole, strokes))

    assert wrong == []
    assert kept_scores >= kept


def test_one_blank_hole_costs_nothing_else_when_the_golfers_rows_never_add_up():
    capture = json.loads((MISTRAL_FIXTURES / "lake_chabot.json").read_text())
    table = capture["pages"][0]["tables"][0]
    soup = BeautifulSoup(table["content"], "html.parser")
    soup.find_all("tr")[5].find_all(["td", "th"])[2].clear()
    table["content"] = str(soup)
    context = "name on shots to green row. row order: shots to green, putts. I am player 1"

    parsed = parse_mistral_scorecard_rows(MistralOCRService.extract_markdown_text(capture), user_context=context)

    assert parsed.score_row == [None, 1, 3, 3, 3, 2, 2, 3, 2, 2, 3, 1, 2, 3, 2, 2, 2, 5]
