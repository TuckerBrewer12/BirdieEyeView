#!/usr/bin/env python3
# usage: python scripts/agents/line_delta.py [BASE]   (BASE defaults to origin/main)
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

from pr_size import is_generated

TEST_MARKERS = ("tests/", ".test.", ".spec.")
KINDS = ("code", "tests", "generated")


def kind(path: str) -> str:
    if is_generated(path):
        return "generated"
    if any(marker in path for marker in TEST_MARKERS):
        return "tests"
    return "code"


def tally(numstat: str) -> dict[str, tuple[int, int]]:
    totals = {name: (0, 0) for name in KINDS}
    for row in numstat.splitlines():
        added, deleted, path = row.split("\t", 2)
        if added == "-":
            continue
        old_added, old_deleted = totals[kind(path)]
        totals[kind(path)] = (old_added + int(added), old_deleted + int(deleted))
    return totals


def table(totals: dict[str, tuple[int, int]]) -> str:
    rows = ["| Lines | Added | Deleted | Net |", "|---|---|---|---|"]
    for name in KINDS:
        added, deleted = totals[name]
        rows.append(f"| {name.capitalize()} | +{added} | -{deleted} | {added - deleted:+d} |")
    return "\n".join(rows)


def main(argv: list[str]) -> int:
    base = argv[1] if len(argv) > 1 else "origin/main"
    numstat = subprocess.run(
        ["git", "diff", "--numstat", "--find-renames", f"{base}...HEAD"],
        check=True, capture_output=True, text=True,
    ).stdout
    print(table(tally(numstat)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
