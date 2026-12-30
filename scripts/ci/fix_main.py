#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from itertools import takewhile

RED = ("failure", "timed_out")
STATUS = "fix-main"

Api = Callable[..., dict]


def gh(path: str, **fields: str) -> dict:
    method = "POST" if fields or path.endswith("/rerun-failed-jobs") else "GET"
    args = [arg for key, value in fields.items() for arg in ("-f", f"{key}={value}")]
    url = f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"
    out = subprocess.run(["gh", "api", "-X", method, url, *args], check=True, stdout=subprocess.PIPE, text=True).stdout
    return json.loads(out) if out.strip() else {}


def main_runs(run: dict, api: Api) -> list[dict]:
    query = "branch=main&event=push&per_page=100"
    return api(f"actions/workflows/{run['workflow_id']}/runs?{query}")["workflow_runs"]


def superseded(run: dict, api: Api) -> bool:
    return any(other["run_number"] > run["run_number"] for other in main_runs(run, api))


def red_streak(run: dict, api: Api) -> list[str]:
    earlier = [other for other in main_runs(run, api) if other["run_number"] < run["run_number"]]
    since_green = takewhile(lambda other: other["conclusion"] != "success", earlier)
    return [run["head_sha"], *(other["head_sha"] for other in since_green if other["conclusion"] in RED)]


def already_called(run: dict, api: Api) -> bool:
    return any(
        status["context"] == STATUS
        for sha in red_streak(run, api)
        for status in api(f"commits/{sha}/status?per_page=100")["statuses"]
    )


def rerun(run: dict, api: Api, sleep: Callable[[float], None]) -> dict:
    api(f"actions/runs/{run['id']}/rerun-failed-jobs")
    while True:
        sleep(20)
        latest = api(f"actions/runs/{run['id']}")
        if latest["run_attempt"] > run["run_attempt"] and latest["status"] == "completed":
            return latest


def report(run: dict, api: Api) -> str:
    jobs = api(f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
    failed = [f"- {job['name']}: {job['html_url']}" for job in jobs if job["conclusion"] in RED]
    return "\n".join([
        f"{run['name']} is red on main at {run['head_sha']}, and stayed red after one rerun.",
        f"Run: {run['html_url']}",
        "Failed jobs:",
        *failed,
    ])


def fire(text: str) -> str:
    request = urllib.request.Request(
        os.environ["FIRE_URL"],
        data=json.dumps({"text": text}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['FIRE_TOKEN']}",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "experimental-cc-routine-2026-04-01",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)["claude_code_session_url"]


def handle(run: dict, api: Api, call_fixer: Callable[[str], str] | None, sleep: Callable[[float], None]) -> str:
    if superseded(run, api):
        return "A newer commit on main has its own run, so that run decides."
    run = rerun(run, api, sleep)
    if run["conclusion"] not in RED:
        return f"The rerun ended as {run['conclusion']}, so there is nothing to fix."
    if already_called(run, api):
        return "The fixer was already called since this workflow was last green."
    text = report(run, api)
    if call_fixer is None:
        return f"::warning title=Fix main::No fixer is set up: add the FIX_MAIN_FIRE_URL and FIX_MAIN_FIRE_TOKEN secrets.\n{text}"
    session = call_fixer(text)
    api(
        f"statuses/{run['head_sha']}",
        state="success", context=STATUS, description="Claude was asked to fix main", target_url=session,
    )
    return f"Called the fixer: {session}\n{text}"


def main() -> int:
    call_fixer = fire if os.environ.get("FIRE_URL") and os.environ.get("FIRE_TOKEN") else None
    print(handle(gh(f"actions/runs/{os.environ['RUN_ID']}"), gh, call_fixer, time.sleep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
