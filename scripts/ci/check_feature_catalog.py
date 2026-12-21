#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATUSES = {"done", "todo", "n/a"}
UI_SPEC = ".ui.spec.ts"
SCREENSHOT_SPEC = ".screenshot.spec.ts"
UNIT_TEST_NAME = re.compile(r"(\.test|Test)\.tsx?$")
TEST_RE = re.compile(r"^([ \t]*)test(\.describe)?\(\s*([\"'`])(.*?)\3", re.MULTILINE)
DESCRIBE_RE = re.compile(r"^describe\(\s*([\"'`])(.*?)\1", re.MULTILINE)
KINDS = {
    "behaviour": "Playwright UI test",
    "rules": "Vitest describe block",
    "states": "page screenshot test",
}


def playwright_tests(specs: list[Path], suffix: str) -> set[str]:
    found: set[str] = set()
    for spec in specs:
        describe = None
        for indent, is_describe, _, title in TEST_RE.findall(spec.read_text()):
            if is_describe:
                describe = describe if indent else title
                continue
            parts = [spec.name.removesuffix(suffix)]
            if indent and describe:
                parts.append(describe)
            found.add(" › ".join([*parts, title]))
    return found


def page_screenshot_spec(path: Path, src: Path) -> bool:
    parts = path.relative_to(src).parts
    return parts[0] != "brand" and "screenshots" not in parts


def vitest_blocks(src: Path) -> set[str]:
    return {
        f"{path.relative_to(src).as_posix()} › {title}"
        for path in sorted(src.rglob("*.ts*"))
        if UNIT_TEST_NAME.search(path.name) and "node_modules" not in path.parts
        for _, title in DESCRIBE_RE.findall(path.read_text())
    }


def catalog_tests(src: Path) -> dict[str, set[str]]:
    screenshots = [p for p in sorted(src.rglob(f"*{SCREENSHOT_SPEC}")) if page_screenshot_spec(p, src)]
    return {
        "behaviour": playwright_tests(sorted(src.rglob(f"*{UI_SPEC}")), UI_SPEC),
        "rules": vitest_blocks(src),
        "states": playwright_tests(screenshots, SCREENSHOT_SPEC),
    }


def operation_ids(openapi: Path) -> set[str]:
    paths = json.loads(openapi.read_text())["paths"]
    return {op["operationId"] for methods in paths.values() for op in methods.values()}


def check_entry(entry: dict, area: str, kind: str, tests: set[str]) -> list[str]:
    errors = []
    eid = entry.get("id", "?")
    if not eid.startswith(f"{area}."):
        errors.append(f"{eid}: ids in {area}.json start with '{area}.'")
    if entry.get("web") not in STATUSES or entry.get("ios") not in STATUSES:
        errors.append(f"{eid}: web and ios are each one of {sorted(STATUSES)}")
    if "test" in entry:
        if entry["test"] not in tests:
            errors.append(f"{eid}: no {KINDS[kind]} is named '{entry['test']}'")
        if entry.get("web") != "done":
            errors.append(f"{eid}: an entry with a web test is web 'done'")
    elif kind != "behaviour":
        errors.append(f"{eid}: {kind} entries name the {KINDS[kind]} that proves them")
    elif not entry.get("says") or entry.get("web") == "done":
        errors.append(f"{eid}: an entry without a test needs 'says' and web 'todo' or 'n/a'")
    return errors


def find_problems(root: Path = ROOT) -> list[str]:
    features = root / "features"
    tests = catalog_tests(root / "frontend" / "src")
    operations = operation_ids(root / "frontend" / "openapi.json")
    no_screen = json.loads((features / "no-screen.json").read_text())
    errors: list[str] = []
    seen: set[str] = set()
    linked: dict[str, dict[str, str]] = {kind: {} for kind in KINDS}
    called: set[str] = set(no_screen)

    for path in sorted(features.glob("*.json")):
        if path.name == "no-screen.json":
            continue
        area = path.stem
        for flow in json.loads(path.read_text())["flows"]:
            called.update(flow["api"])
            unknown = sorted(set(flow["api"]) - operations)
            errors += [f"{flow['id']}: no operationId '{op}' in openapi.json" for op in unknown]
            entries = [(kind, entry) for kind in KINDS for entry in flow.get(kind, [])]
            for item in [flow, *(entry for _, entry in entries)]:
                if item["id"] in seen:
                    errors.append(f"{item['id']}: id used twice")
                seen.add(item["id"])
            for kind, entry in entries:
                errors += check_entry(entry, area, kind, tests[kind])
                if "test" in entry:
                    if entry["test"] in linked[kind]:
                        errors.append(f"{entry['test']}: linked from {linked[kind][entry['test']]} and {entry['id']}")
                    linked[kind][entry["test"]] = entry["id"]

    for kind, label in KINDS.items():
        errors += [
            f"The {label} '{test}' has no catalog entry. Add it to its flow's \"{kind}\" in features/: "
            f'{{"id": "<area>.<name>", "test": "{test}", "web": "done", "ios": "todo"}}'
            for test in sorted(tests[kind] - linked[kind].keys())
        ]
    errors += [
        f"{op} is in no flow's api. Add it to the flow that calls it, or to features/no-screen.json with a reason"
        for op in sorted(operations - called)
    ]
    return errors


def main() -> int:
    errors = find_problems()
    for err in errors:
        print(f"::error file=features::{err}")
    if errors:
        print(f"\n{len(errors)} feature catalog problem(s) found.", file=sys.stderr)
        return 1
    print("OK: every UI test, Vitest block, page screenshot and API operation is in the feature catalog.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
