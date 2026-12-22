import json

from scripts.quick_scan_eval import SCORECARD_DIR, SUITE_MANIFEST_PATHS, load_cases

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
