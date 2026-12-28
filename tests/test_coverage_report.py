from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BOTS = ROOT / ".github" / "review-bots"
sys.path.insert(0, str(BOTS))

import coverage_report


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", *identity, *args], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, path: str, text: str) -> str:
    file = repo / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", path)
    return git(repo, "rev-parse", "HEAD")


@pytest.mark.parametrize("segment, numbers", [("AAAA", [0, 0, 0, 0]), ("CADV", [1, 0, -1, -10]), ("gBAAgB", [16, 0, 0, 16])])
def test_decodes_source_map_segments(segment, numbers):
    assert coverage_report.decode_vlq(segment) == numbers


def test_instrumented_lines_are_reported_as_source_lines():
    record = {
        "statementMap": {
            "0": {"start": {"line": 1, "column": 0}},
            "1": {"start": {"line": 2, "column": 6}},
            "2": {"start": {"line": 3, "column": 0}},
        },
        "s": {"0": 1, "1": 0, "2": 1},
        "inputSourceMap": {"mappings": "AAEA;AAGA,KACA;"},
    }

    assert coverage_report.coverage_lines(record) == ({3, 7}, {3})


def test_lines_without_a_source_map_are_kept():
    record = {"statementMap": {"0": {"start": {"line": 4, "column": 2}}}, "s": {"0": 1}}

    assert coverage_report.coverage_lines(record) == ({4}, {4})


def test_reports_when_main_moved_on_and_playwright_made_the_clone_shallow(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-qb", "main")
    shutil.copytree(BOTS, repo / ".github" / "review-bots", ignore=shutil.ignore_patterns("__pycache__"))
    commit(repo, "frontend/src/page.ts", "export const first = 1;\n")
    git(repo, "checkout", "-qb", "feature")
    commit(repo, "frontend/src/feature.ts", "export const added = 1;\n")
    git(repo, "checkout", "-q", "main")
    base = commit(repo, "frontend/src/other.ts", "export const other = 1;\n")
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge", "feature")
    (repo / ".git" / "shallow").write_text(f"{base}\n")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    posted = tmp_path / "posted.json"
    scripts = {
        "agent": "#!/bin/sh\nexit 1\n",
        "gh": f'#!/bin/sh\ncase "$*" in *POST*) cat > "{posted}" ;; *) echo "[]" ;; esac\n',
    }
    for name, script in scripts.items():
        (bin_dir / name).write_text(script)
        (bin_dir / name).chmod(0o755)

    done = subprocess.run(
        ["bash", ".github/review-bots/run-coverage.sh"],
        cwd=repo,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "GITHUB_REPOSITORY": "owner/repo",
            "PR_NUMBER": "1",
            "BASE_SHA": base,
            "HEAD_SHA": git(repo, "rev-parse", "HEAD^2"),
        },
    )

    assert done.returncode == 0, done.stdout + done.stderr
    assert "Frontend test coverage" in posted.read_text()
