import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".codex/skills/recall/scripts/collect.py"
spec = importlib.util.spec_from_file_location("recall_collect", SCRIPT)
collect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect)


def comment(number, body, reply_to=None):
    return {
        "id": number, "body": body, "in_reply_to_id": reply_to, "created_at": f"2026-12-0{number}",
        "html_url": f"https://example.test/{number}", "path": "api/scan.py",
    }


@pytest.mark.parametrize("reply, outcome", [
    ("Fixed in 25641b3a: the file is copied too.", "fixed"),
    ("Done in fb6e7b3d: the page picks the words.", "fixed"),
    ("Right. I reproduced it.", "fixed"),
    ("Not a bug: tar does this by default.", "declined"),
    ("Keeping this on purpose. It was fixed that way earlier.", "declined"),
    ("Checked.", "unknown"),
])
def test_a_reply_says_whether_the_finding_was_fixed(reply, outcome):
    [finding] = collect.review_findings([comment(1, "This drops a row."), comment(2, reply, reply_to=1)])
    assert (finding["outcome"], finding["text"]) == (outcome, "This drops a row.")


def test_a_board_finding_counts_as_fixed_once_a_later_round_is_approved():
    finding = {"title": "Lost score", "body": "Hole 9 is dropped.", "priority": "P1", "file": "/x/worktrees/a/api/scan.py"}

    def request(task, status, updated, findings):
        return {
            "id": updated, "task": task, "phase": "implementation", "status": status, "updated": updated,
            "review": {"findings": findings},
        }

    found = list(collect.board_findings({"requests": [
        request("read", "changes_requested", "2026-12-01", [finding]), request("read", "approved", "2026-12-02", []),
        request("save", "changes_requested", "2026-12-03", [finding]),
    ]}))
    assert [(item["outcome"], item["file"]) for item in found] == [("fixed", "api/scan.py"), ("unknown", "api/scan.py")]


def test_a_thread_gives_what_the_user_typed_and_what_failed():
    failed = [{"type": "tool_result", "is_error": True, "content": "Exit code 1"}]
    entries = [
        {"type": "user", "origin": {"kind": "human"}, "message": {"content": "that is wrong"}},
        {"type": "user", "origin": {"kind": "human"}, "message": {"content": "<command-name>/clear</command-name>"}},
        {"type": "user", "message": {"content": "a notification"}},
        {"type": "user", "message": {"content": failed}},
        {"type": "assistant", "message": {"content": "done"}},
    ]
    items = list(collect.thread_items(iter([*map(json.dumps, entries), "{cut off"]), "thread"))
    assert [(item["source"], item["text"], item["ref"]) for item in items] == [
        ("user", "that is wrong", "thread:1"), ("tool_error", "Exit code 1", "thread:4"),
    ]


def test_a_repeated_error_is_kept_once_with_every_place_it_happened():
    errors = [
        {"source": "tool_error", "at": str(n), "ref": f"t:{n}", "text": f"line {n} failed in /tmp/{n}"} for n in range(3)
    ]
    [kept] = collect.without_repeats(errors)
    assert kept["refs"] == ["t:0", "t:1", "t:2"]


def test_the_same_finding_on_two_pull_requests_stays_two_incidents():
    first, second = comment(1, "This drops a row."), comment(2, "This drops a row.")
    found = list(collect.review_findings([first, second, comment(3, "Fixed.", reply_to=2)]))
    assert [(i["ref"], i["outcome"]) for i in collect.without_repeats(found)] == [
        (first["html_url"], "unknown"), (second["html_url"], "fixed"),
    ]


@pytest.mark.parametrize("failure", [FileNotFoundError("gh"), subprocess.CalledProcessError(1, "gh")])
def test_local_sources_are_still_collected_when_github_cannot_be_read(tmp_path, monkeypatch, capsys, failure):
    def unavailable():
        raise failure

    root = tmp_path / "repo"
    threads = tmp_path / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))
    threads.mkdir(parents=True)
    typed = {"type": "user", "origin": {"kind": "human"}, "message": {"content": "that is wrong"}}
    (threads / "a.jsonl").write_text(json.dumps(typed))
    monkeypatch.setattr(collect, "fetch_comments", unavailable)
    monkeypatch.setattr(collect, "main_checkout", lambda: root)
    monkeypatch.setattr(collect.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "argv", ["collect.py"])
    assert collect.main() == 0
    [item] = (root / ".codex/change-artifacts/recall/items.jsonl").read_text().splitlines()
    assert json.loads(item)["text"] == "that is wrong"
    assert "Skipped pull request comments" in capsys.readouterr().err


@pytest.mark.parametrize("text", [
    '{"password": "hunter two"}', "password='hunter two'", '{\\"client_secret\\": \\"hunter two\\"}',
    'API_TOKEN="hunter \\" two"', "password: 'hunter two",
    json.dumps(json.dumps({"password": 'hunter " two'})), json.dumps(json.dumps(json.dumps({"password": 'hunter " two'}))),
    "password='hunter\ntwo'", "password=hunter, two",
])
def test_everything_after_a_secrets_name_is_hidden(text):
    cleaned = collect.clean(text)
    assert "<hidden>" in cleaned and "hunter" not in cleaned and "two" not in cleaned


@pytest.mark.parametrize("secret", [
    "someone@example.com", "postgres://user:hunter2@db/app", "sk-" + "abcdefghijklmnopqrstuv",
])
def test_private_values_are_hidden(secret):
    cleaned = collect.clean(f"it failed with {secret} today")
    assert secret not in cleaned and cleaned.startswith("it failed with ") and cleaned.endswith("today")
