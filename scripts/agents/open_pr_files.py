#!/usr/bin/env python3
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor

from github import get_all

AT_ONCE = 16


def rows(pulls: list[dict], files_of) -> list[str]:
    with ThreadPoolExecutor(AT_ONCE) as pool:
        files = pool.map(files_of, [pull["number"] for pull in pulls])
        return [f"{pull['number']}\t{path}" for pull, paths in zip(pulls, files) for path in paths]


def main() -> int:
    pulls = get_all("pulls?state=open")
    print("\n".join(rows(pulls, lambda n: [f["filename"] for f in get_all(f"pulls/{n}/files")])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
