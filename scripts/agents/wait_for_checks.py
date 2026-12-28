#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time

from github import get, get_all

PASSED = {"success", "neutral", "skipped"}
GREEN, FAILED, STILL_RUNNING = 0, 1, 2


def commit_of(target: str | None) -> str:
    if target and target.isdigit():
        return get(f"pulls/{target}")["head"]["sha"]
    return subprocess.run(
        ["git", "rev-parse", target or "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()


def newest_of_each(checks: list[dict]) -> list[dict]:
    newest = {}
    for check in sorted(checks, key=lambda c: c["started_at"] or ""):
        newest[check["name"]] = check
    return list(newest.values())


def verdict(checks: list[dict], wait_for_all: bool) -> int:
    pending = [c for c in checks if c["status"] != "completed"]
    failed = [c for c in checks if c["status"] == "completed" and c["conclusion"] not in PASSED]
    if failed and not (pending and wait_for_all):
        return FAILED
    return GREEN if checks and not pending else STILL_RUNNING


def report(checks: list[dict]) -> str:
    lines = [f"{len(checks)} checks"]
    for check in sorted(checks, key=lambda c: c["name"]):
        state = check["conclusion"] or check["status"]
        if state not in PASSED:
            lines.append(f"{state}: {check['name']} {check['html_url']}")
    return "\n".join(lines)


def wait(fetch, wait_for_all: bool, timeout: float, interval: float, now=time.monotonic, sleep=time.sleep):
    deadline = now() + timeout
    green_names = None
    while True:
        checks = fetch()
        outcome = verdict(checks, wait_for_all)
        names = {c["name"] for c in checks}
        if outcome == FAILED or (outcome == GREEN and names == green_names):
            return outcome, checks
        green_names = names if outcome == GREEN else None
        if now() + interval > deadline:
            return STILL_RUNNING, checks
        sleep(interval)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Wait for a commit's checks and stop at the first failure. Exits 0 green, 1 failed, 2 still running."
    )
    parser.add_argument("target", nargs="?", help="PR number, branch or commit (default: HEAD)")
    parser.add_argument("--only", default="", help="only checks whose name matches this pattern, such as 'Bot'")
    parser.add_argument("--all", action="store_true", help="wait for every check, even after one fails")
    parser.add_argument("--timeout", type=float, default=540)
    parser.add_argument("--interval", type=float, default=10)
    args = parser.parse_args()

    commit = commit_of(args.target)
    wanted = re.compile(args.only)

    def fetch() -> list[dict]:
        checks = get_all(f"commits/{commit}/check-runs", key="check_runs")
        return newest_of_each([c for c in checks if wanted.search(c["name"])])

    outcome, checks = wait(fetch, args.all, args.timeout, args.interval)
    print(f"{commit[:7]} {('green', 'failed', 'still running')[outcome]}, {report(checks)}")
    return outcome


if __name__ == "__main__":
    sys.exit(main())
