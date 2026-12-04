#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQUIREMENTS = ("requirements.txt", "requirements-dev.txt")


def unpinned_lines(path: Path) -> list[tuple[int, str]]:
    unpinned = []
    for lineno, raw in enumerate(path.read_text().splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if "==" not in line:
            unpinned.append((lineno, line))
    return unpinned


def main() -> int:
    total = 0
    for name in REQUIREMENTS:
        for lineno, line in unpinned_lines(ROOT / name):
            total += 1
            print(
                f"::error file={name},line={lineno}::"
                f"'{line}' is not pinned to an exact version. Use '{line}==<version>' "
                f"(pip freeze, then keep runtime packages in requirements.txt and test tools in requirements-dev.txt)."
            )

    if total:
        print(f"\n{total} unpinned dependency(ies).", file=sys.stderr)
        return 1

    print("OK: every entry in requirements.txt and requirements-dev.txt is pinned with ==.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
