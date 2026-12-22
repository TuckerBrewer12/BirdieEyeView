import json

from scripts.quick_scan_eval import CARD_KEY_PATHS, SCORECARD_DIR, SUITE_MANIFEST_PATHS, load_cases, load_other_players

SOURCES = json.loads((SCORECARD_DIR / "synthetic_sources.json").read_text(encoding="utf-8"))


def test_synthetic_cases_are_labelled_apart_from_real_cards():
    synthetic = load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False)
    real = load_cases(SUITE_MANIFEST_PATHS["large"]) + load_cases(SUITE_MANIFEST_PATHS["quick"])

    assert synthetic
    assert all(case.case_id.startswith("syn_") and case.image.startswith("syn_") for case in synthetic)
    assert not {case.case_id for case in synthetic} & {case.case_id for case in real}
    assert not {case.image for case in synthetic} & {case.image for case in real}


def test_every_synthetic_card_names_its_source_page():
    synthetic = load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False)
    images = {source["image"] for source in SOURCES.values()}

    assert {case.image for case in synthetic} <= images
    assert all(source["url"].startswith("http") and source["course"] for source in SOURCES.values())


def test_synthetic_answer_keys_are_consistent():
    for case in load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False):
        strokes = case.expected["strokes"]
        putts = case.expected.get("putts")
        to_green = case.expected.get("shots_to_green")
        for hole, score in strokes.items():
            assert 1 <= score <= 12, (case.case_id, hole)
            if putts:
                assert 1 <= putts[hole] < score, (case.case_id, hole)
            if to_green:
                assert to_green[hole] + putts[hole] == score, (case.case_id, hole)


CARD_KEYS = json.loads((SCORECARD_DIR / "synthetic_card_keys.json").read_text(encoding="utf-8"))["cards"]
LABELS = {"orientation", "layout", "capture", "sideways", "player_count", "row_style", "net_filled"}


def test_every_synthetic_case_carries_its_card_labels():
    for case in load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False):
        card = CARD_KEYS[case.image]["labels"]
        assert set(case.labels) == LABELS, case.case_id
        assert all(case.labels[name] == card[name] for name in LABELS), case.case_id
        assert card["player_count"] == len(CARD_KEYS[case.image]["players"]), case.case_id


def test_card_keys_hold_each_graded_case_as_its_headline_player():
    cases = load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False)
    headline = {pl["id"]: (image, pl) for image, card in CARD_KEYS.items() for pl in card["players"] if pl["headline"]}

    assert set(headline) == {case.case_id for case in cases}
    for case in cases:
        image, player = headline[case.case_id]
        assert image == case.image and player["user_context"] == case.user_context
        assert {f: {int(h): v for h, v in holes.items()} for f, holes in player["expected"].items()} == case.expected


def test_other_players_load_apart_from_the_headline_cases():
    cases = load_cases(SUITE_MANIFEST_PATHS["synthetic"], require_images=False)
    others = load_other_players(CARD_KEY_PATHS["synthetic"], cases, require_images=False)

    assert others and not any(case.headline for case in others)
    assert len(cases) + len(others) == sum(len(card["players"]) for card in CARD_KEYS.values())
    assert not {case.case_id for case in others} & {case.case_id for case in cases}


def test_every_written_cell_agrees_with_the_answer_keys_and_totals():
    for card in CARD_KEYS.values():
        par_by_hole = {}
        for player in card["players"]:
            strokes = player["expected"]["strokes"]
            for field, holes in player["cells"].items():
                assert set(holes) == {str(h) for h in range(1, 19)}, (player["id"], field)
                for hole, value in holes.items():
                    if field == "to_par":
                        assert par_by_hole.setdefault(hole, strokes[hole] - value) == strokes[hole] - value, player["id"]
                    else:
                        assert value == player["expected"][field][hole], (player["id"], field, hole)
            for field, totals in player["totals"].items():
                holes = player["cells"][field]
                front = sum(holes[str(h)] for h in range(1, 10))
                back = sum(holes[str(h)] for h in range(10, 19))
                assert totals == {k: {"front": front, "back": back, "total": front + back}[k] for k in totals}, player["id"]
