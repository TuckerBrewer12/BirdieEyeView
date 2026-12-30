#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPO = "TuckerBrewer12/BirdieEyeView"
PRIVATE = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<email>"),
    (re.compile(r"\b\w+://[^\s/@]+@\S+"), "<url with credentials>"),
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"), "<token>"),
    (re.compile(r"\b(?:sk|pk|gh[a-z]|github_pat|sntry[a-z]|AIza|AKIA)[-_]?[\w-]{16,}"), "<token>"),
    (
        re.compile(
            r"""(?i)([\w-]*(?:api[_-]?key|token|secret|password|passwd|dsn)[\w-]*\\*["']?\s*[=:]\s*)"""
            r"""(?:"(?:\\.|[^"\\])*(?:"|$)|'(?:\\.|[^'\\])*(?:'|$))?[^\n]*""",
            re.DOTALL,
        ),
        r"\1<hidden>",
    ),
]
FIXED = re.compile(r"\b(?:fixed|addressed|corrected|(?:done|added) in [0-9a-f]{7,40})\b|^right\b", re.IGNORECASE)
NOT_FIXED = re.compile(
    r"^(?:no change|keeping (?:this|it)|not (?:changing|fixing)|leaving (?:this|it)|not a bug|by design)\b"
    r"|\b(?:won't fix|false positive)\b",
    re.IGNORECASE,
)
VARIES = re.compile(r"/[^\s:'\"]+|0x[0-9a-f]+|\b[0-9a-f]{7,40}\b|\d+")
INJECTED = ("<", "This session is being continued", "Stop hook feedback", "[Request interrupted")

Item = dict[str, Any]


def clean(text: str, limit: int = 1500) -> str:
    for pattern, replacement in PRIVATE:
        text = pattern.sub(replacement, text)
    return text.strip()[:limit]


def board_findings(state: dict) -> Iterator[Item]:
    requests = state.get("requests", [])
    approved = {(r["task"], r["phase"]): r["updated"] for r in requests if r["status"] == "approved"}
    for request in requests:
        later_approved = approved.get((request["task"], request["phase"]), "") > request["updated"]
        for finding in (request.get("review") or {}).get("findings", []):
            yield {
                "source": "codex", "ref": f"{request['task']}/{request['phase']}/{request['id']}",
                "at": request["updated"], "file": re.sub(r"^.*/worktrees/[^/]+/", "", finding["file"]),
                "priority": finding["priority"], "outcome": "fixed" if later_approved else "unknown",
                "text": clean(f"{finding['title']}\n{finding['body']}"),
            }


def outcome_of(replies: list[str]) -> str:
    for reply in reversed(replies):
        if NOT_FIXED.search(reply.strip()):
            return "declined"
        if FIXED.search(reply.strip()):
            return "fixed"
    return "unknown"


def review_findings(comments: list[dict]) -> Iterator[Item]:
    replies: dict[int, list[str]] = {}
    for comment in sorted(comments, key=lambda c: c["created_at"]):
        if comment.get("in_reply_to_id"):
            replies.setdefault(comment["in_reply_to_id"], []).append(comment["body"])
    for comment in comments:
        if not comment.get("in_reply_to_id"):
            yield {
                "source": "pr", "ref": comment["html_url"], "at": comment["created_at"], "file": comment["path"],
                "outcome": outcome_of(replies.get(comment["id"], [])), "text": clean(comment["body"]),
                "reply": clean(replies.get(comment["id"], [""])[-1], 600),
            }


def _text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    blocks = content if isinstance(content, list) else []
    return "\n".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")


def thread_items(lines: Iterator[str], ref: str) -> Iterator[Item]:
    for number, line in enumerate(lines, 1):
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        where = {"ref": f"{ref}:{number}", "at": entry.get("timestamp", ""), "outcome": "unknown"}
        content = (entry.get("message") or {}).get("content")
        text = _text_of(content)
        if (entry.get("origin") or {}).get("kind") == "human" and text and not text.startswith(INJECTED):
            yield {"source": "user", **where, "text": clean(text, 600)}
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                yield {"source": "tool_error", **where, "text": clean(_text_of(block.get("content")), 600)}


def without_repeats(items: list[Item]) -> list[Item]:
    kept: dict[tuple, Item] = {}
    for item in sorted(items, key=lambda i: str(i["at"])):
        text = str(item["text"])
        repeats = item["source"] == "tool_error"
        first = kept.setdefault(
            (item["source"], VARIES.sub("#", text)[:200]) if repeats else (item["source"], item["ref"], text),
            {**item, "refs": []} if repeats else item,
        )
        if repeats:
            first["refs"] = [*first["refs"], item["ref"]]
    return list(kept.values())


def fetch_comments() -> list[dict]:
    result = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", f"repos/{REPO}/pulls/comments?per_page=100"],
        capture_output=True, text=True, check=True,
    )
    return [comment for page in json.loads(result.stdout) for comment in page]


def main_checkout() -> Path:
    common = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True, text=True, check=True
    )
    return Path(common.stdout.strip()).parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Gather past review findings, corrections and errors into one local file.")
    parser.add_argument("--since", default="", help="Keep items from this date on (YYYY-MM-DD).")
    parser.add_argument("--no-github", action="store_true", help="Skip pull request review comments.")
    args = parser.parse_args()

    root = main_checkout()
    items: list[Item] = []
    board = root / ".codex/change-artifacts/agent-board/state.json"
    if board.exists():
        items += board_findings(json.loads(board.read_text()))
    if not args.no_github:
        try:
            items += review_findings(fetch_comments())
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
            sys.stderr.write(f"Skipped pull request comments, GitHub could not be read: {type(error).__name__}\n")
    threads = Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(root))
    for thread in sorted(threads.glob("*.jsonl")):
        with thread.open(errors="replace") as lines:
            items += thread_items(lines, thread.name)

    items = without_repeats([item for item in items if str(item["at"]) >= args.since])
    out = root / ".codex/change-artifacts/recall/items.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items))
    counts = Counter((str(item["source"]), str(item["outcome"])) for item in items)
    sys.stdout.write(f"{out}\n" + "".join(f"{n:5} {source} ({outcome})\n" for (source, outcome), n in counts.most_common()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
