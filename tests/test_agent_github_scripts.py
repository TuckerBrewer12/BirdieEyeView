from __future__ import annotations

import sys
from pathlib import Path

AGENT_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "agents"
if str(AGENT_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(AGENT_SCRIPTS))

import github
from open_pr_files import rows
from wait_for_checks import FAILED, GREEN, STILL_RUNNING, newest_of_each, report, wait


def _check(name: str, conclusion: str | None):
    return {
        "name": name, "conclusion": conclusion, "html_url": f"https://example.com/{name}",
        "status": "completed" if conclusion else "in_progress",
    }


def _wait(*polls, wait_for_all=False, timeout=60):
    clock = [0.0]
    remaining = list(polls)

    def fetch():
        return remaining.pop(0) if len(remaining) > 1 else remaining[0]

    def sleep(seconds):
        clock[0] += seconds

    outcome, checks = wait(fetch, wait_for_all, timeout, 10, now=lambda: clock[0], sleep=sleep)
    return outcome, checks, clock[0]


def test_stops_at_the_first_failure_while_others_still_run():
    outcome, _, waited = _wait([_check("Lint", None)], [_check("Lint", "failure"), _check("Tests", None)])

    assert (outcome, waited) == (FAILED, 10)


def test_can_wait_for_every_check_after_a_failure():
    failing = _check("Lint", "failure")

    outcome, _, waited = _wait([failing, _check("Tests", None)], [failing, _check("Tests", "success")], wait_for_all=True)

    assert (outcome, waited) == (FAILED, 10)


def test_green_needs_two_looks_so_late_checks_are_not_missed():
    first = _check("Lint", "success")

    outcome, checks, waited = _wait([first], [first, _check("Review Bot", None)], [first, _check("Review Bot", "neutral")])

    assert (outcome, len(checks), waited) == (GREEN, 2, 30)


def test_no_checks_yet_is_not_green():
    outcome, _, waited = _wait([], timeout=30)

    assert (outcome, waited) == (STILL_RUNNING, 30)


def test_a_check_cancelled_by_a_newer_run_of_itself_does_not_count():
    replaced = _check("PR size", "cancelled") | {"started_at": "2026-12-24T10:00:00Z"}
    rerun = _check("PR size", "success") | {"started_at": "2026-12-24T10:00:05Z"}

    assert newest_of_each([rerun, replaced]) == [rerun]


def test_report_names_only_what_is_not_passing():
    text = report([_check("Tests", None), _check("Lint", "failure"), _check("Size", "success")])

    assert text.splitlines() == [
        "3 checks", "failure: Lint https://example.com/Lint", "in_progress: Tests https://example.com/Tests",
    ]


def test_every_page_is_read(monkeypatch):
    pages = {1: [{"n": n} for n in range(100)], 2: [{"n": 100}]}
    asked = []

    def get(path):
        asked.append(path)
        return {"check_runs": pages[len(asked)]}

    monkeypatch.setattr(github, "get", get)

    assert len(github.get_all("commits/abc/check-runs", key="check_runs")) == 101
    assert asked == ["commits/abc/check-runs?per_page=100&page=1", "commits/abc/check-runs?per_page=100&page=2"]


def test_open_pr_files_keep_the_order_of_the_pull_requests():
    files = {7: ["a.py", "b.py"], 3: ["a.py"]}

    assert rows([{"number": 7}, {"number": 3}], files.__getitem__) == ["7\ta.py", "7\tb.py", "3\ta.py"]
