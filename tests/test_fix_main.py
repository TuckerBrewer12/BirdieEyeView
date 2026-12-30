from __future__ import annotations

import sys
from pathlib import Path

import pytest

CI_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts" / "ci"
if str(CI_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(CI_SCRIPTS))

from fix_main import handle

SESSION = "https://claude.ai/code/session_x"


def _run(number: int, conclusion: str | None, attempt: int = 1) -> dict:
    return {
        "id": number, "run_number": number, "run_attempt": attempt, "workflow_id": 7, "name": "Tests",
        "status": "completed", "conclusion": conclusion, "head_sha": f"sha{number}", "html_url": f"https://run/{number}",
    }


class FakeGitHub:
    def __init__(self, history: list[dict], rerun_ends: str = "failure", called_on: tuple[str, ...] = ()):
        self.history = history
        self.rerun_ends = rerun_ends
        self.called_on = list(called_on)
        self.reruns: list[str] = []

    def __call__(self, path: str, **fields: str) -> dict:
        if path.endswith("/rerun-failed-jobs"):
            self.reruns.append(path)
            return {}
        if path.startswith("actions/workflows/"):
            return {"workflow_runs": sorted(self.history, key=lambda run: -run["run_number"])}
        if path.startswith("commits/"):
            contexts = ["fix-main"] if path.split("/")[1] in self.called_on else ["other"]
            return {"statuses": [{"context": context} for context in contexts]}
        if path.startswith("statuses/"):
            assert fields["target_url"] == SESSION
            self.called_on.append(path.split("/")[1])
            return {}
        if "/jobs" in path:
            return {"jobs": [
                {"name": "Python tests", "conclusion": "failure", "html_url": "https://job/1"},
                {"name": "PostgreSQL integration", "conclusion": "success", "html_url": "https://job/2"},
            ]}
        return _run(int(path.split("/")[2]), self.rerun_ends, attempt=2)


def _handle(github: FakeGitHub, run: dict) -> tuple[str, list[str]]:
    calls: list[str] = []
    result = handle(run, github, lambda text: calls.append(text) or SESSION, lambda _seconds: None)
    return result, calls


def test_a_failure_that_survives_the_rerun_calls_the_fixer_with_the_failed_jobs():
    red = _run(5, "failure")
    github = FakeGitHub([_run(4, "success"), red])

    _, calls = _handle(github, red)

    assert len(github.reruns) == 1
    assert len(calls) == 1
    assert "sha5" in calls[0] and "Python tests: https://job/1" in calls[0] and "PostgreSQL" not in calls[0]
    assert github.called_on == ["sha5"]


@pytest.mark.parametrize("ending", ["success", "cancelled"])
def test_a_rerun_that_is_not_red_calls_nobody(ending):
    red = _run(5, "failure")

    assert _handle(FakeGitHub([red], rerun_ends=ending), red)[1] == []


def test_a_newer_run_on_main_is_left_to_decide_and_is_not_cancelled_by_a_rerun():
    red = _run(5, "failure")
    github = FakeGitHub([red, _run(6, None)])

    assert _handle(github, red)[1] == []
    assert github.reruns == []


@pytest.mark.parametrize(
    "between, calls_expected",
    [("failure", 0), ("cancelled", 0), ("success", 1)],
)
def test_one_call_until_main_is_green_again(between, calls_expected):
    red = _run(5, "failure")
    github = FakeGitHub([_run(3, "failure"), _run(4, between), red], called_on=("sha3",))

    assert len(_handle(github, red)[1]) == calls_expected


def test_a_red_run_nobody_was_called_for_does_not_silence_the_next_one():
    red = _run(5, "failure")

    assert len(_handle(FakeGitHub([_run(4, "failure"), red]), red)[1]) == 1


def test_without_the_secrets_it_still_reruns_and_says_what_is_missing():
    red = _run(5, "failure")
    github = FakeGitHub([red])

    message = handle(red, github, None, lambda _seconds: None)

    assert len(github.reruns) == 1 and "FIX_MAIN_FIRE_URL" in message and github.called_on == []
