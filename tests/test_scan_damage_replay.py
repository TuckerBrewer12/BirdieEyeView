import json
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from models.hole_layout import FULL_ROUND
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


def read_after(case, damage: str, hole: int) -> ScanAssembly:
    capture = json.loads((MISTRAL_FIXTURES / f"{Path(case.image).stem}.json").read_text())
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


@pytest.mark.parametrize(("case_id", "damage", "kept"), [
    ("half_moon_bay_g", "decompose", 324), ("half_moon_bay_t", "decompose", 186),
    ("blue_rock_tucker", "decompose", 162), ("eagle_vines_tucker", "decompose", 162),
    ("half_moon_bay_g", "clear", 18), ("half_moon_bay_t", "clear", 8),
    ("blue_rock_tucker", "clear", 145), ("eagle_vines_tucker", "clear", 9),
])
def test_one_damaged_score_never_moves_another(case_id, damage, kept):
    case = QUICK_CASES[case_id]
    kept_scores, wrong = 0, []
    for damaged in FULL_ROUND:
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
