from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CI_SCRIPTS = ROOT / "scripts" / "ci"
if str(CI_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(CI_SCRIPTS))

from check_feature_catalog import find_problems

SPEC = """test("a round saves", () => {});
test.describe("on a phone", () => {
  test("a round saves", () => {});
});
"""
SAVES = {"id": "scan.saves", "test": "ScanPage › a round saves", "web": "done", "ios": "todo"}
PHONE = {"id": "scan.phone-saves", "test": "ScanPage › on a phone › a round saves", "web": "done", "ios": "todo"}
RULE = {"id": "scan.strokes", "test": "domain/tests/scan.test.ts › strokesToCheck", "web": "done", "ios": "todo"}
STATE = {"id": "scan.state-review", "test": "ScanPage › the card under review", "web": "done", "ios": "todo"}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    spec = tmp_path / "frontend/src/pages/scan/tests/ScanPage.ui.spec.ts"
    spec.parent.mkdir(parents=True)
    spec.write_text(SPEC)
    spec.with_name("ScanPage.screenshot.spec.ts").write_text('test("the card under review", () => {});')
    kit = tmp_path / "frontend/src/brand/tests/Button.screenshot.spec.ts"
    kit.parent.mkdir(parents=True)
    kit.write_text('test("hover", () => {});')
    unit = tmp_path / "frontend/src/domain/tests/scan.test.ts"
    unit.parent.mkdir(parents=True)
    unit.write_text('describe("strokesToCheck", () => {\n  describe("nested", () => {});\n});')
    openapi = {"paths": {"/scan/save": {"post": {"operationId": "save"}}, "/tees": {"get": {"operationId": "tees"}}}}
    (tmp_path / "frontend/openapi.json").write_text(json.dumps(openapi))
    (tmp_path / "features").mkdir()
    (tmp_path / "features/no-screen.json").write_text(json.dumps({"tees": "No screen yet"}))
    return tmp_path


def write_catalog(
    repo: Path, *entries: dict, api: list[str] | None = None, rules: tuple = (RULE,), states: tuple = (STATE,)
) -> None:
    flow = {"id": "scan.save", "says": "Save a round", "api": api or ["save"], "behaviour": list(entries)}
    flow |= {"rules": list(rules), "states": list(states)}
    (repo / "features/scan.json").write_text(json.dumps({"area": "scan", "flows": [flow]}))


def test_a_catalog_covering_every_test_and_operation_passes(repo: Path) -> None:
    write_catalog(repo, SAVES, PHONE)
    assert find_problems(repo) == []


def test_a_test_without_an_entry_fails_with_the_line_to_add(repo: Path) -> None:
    write_catalog(repo, SAVES)
    [error] = find_problems(repo)
    assert "UI test 'ScanPage › on a phone › a round saves' has no catalog entry" in error


@pytest.mark.parametrize(("kind", "label"), [("rules", "Vitest describe block"), ("states", "page screenshot test")])
def test_a_rule_or_state_without_an_entry_fails(repo: Path, kind: str, label: str) -> None:
    write_catalog(repo, SAVES, PHONE, **{kind: ()})
    [error] = find_problems(repo)
    assert error.startswith(f"The {label} ")


def test_a_rule_needs_its_test(repo: Path) -> None:
    write_catalog(repo, SAVES, PHONE, rules=(RULE, {"id": "scan.gap", "says": "A gap", "web": "todo", "ios": "todo"}))
    assert find_problems(repo) == ["scan.gap: rules entries name the Vitest describe block that proves them"]


def test_an_operation_in_no_flow_fails(repo: Path) -> None:
    write_catalog(repo, SAVES, PHONE, api=["tees"])
    [error] = find_problems(repo)
    assert error.startswith("save is in no flow's api")


@pytest.mark.parametrize(
    ("entries", "problem"),
    [
        ([SAVES, PHONE, {**PHONE, "id": "scan.again"}], "linked from scan.phone-saves and scan.again"),
        ([SAVES, PHONE, {**SAVES}], "scan.saves: id used twice"),
        ([SAVES, {**PHONE, "web": "todo"}], "an entry with a web test is web 'done'"),
        ([SAVES, {**PHONE, "ios": "later"}], "web and ios are each one of"),
        ([SAVES, {**PHONE, "id": "rounds.phone-saves"}], "ids in scan.json start with 'scan.'"),
        ([SAVES, PHONE, {"id": "scan.gap", "web": "todo", "ios": "todo"}], "needs 'says'"),
        ([SAVES, PHONE, {"id": "scan.gap", "says": "A gap", "web": "done", "ios": "todo"}], "needs 'says'"),
        ([SAVES, PHONE, {**PHONE, "id": "scan.gone", "test": "ScanPage › renamed"}], "no Playwright UI test"),
    ],
)
def test_a_malformed_entry_fails(repo: Path, entries: list[dict], problem: str) -> None:
    write_catalog(repo, *entries)
    assert any(problem in error for error in find_problems(repo))
