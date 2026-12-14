import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_claude_md_is_agents_md():
    claude = ROOT / "CLAUDE.md"
    assert claude.is_symlink() and claude.readlink() == Path("AGENTS.md"), (
        "CLAUDE.md must stay a symlink to AGENTS.md so every agent reads one file. Edit AGENTS.md."
    )


def _agent_text_files():
    skill_dirs = [ROOT / ".codex/skills", ROOT / ".claude/skills", ROOT / ".github/review-bots"]
    return [ROOT / "AGENTS.md", *(p for d in skill_dirs for p in d.rglob("*.md") if "vendor" not in p.parts)]


def _skill_names():
    return {p.name for d in (ROOT / ".codex/skills", ROOT / ".claude/skills") for p in d.iterdir() if p.is_dir()}


def test_agent_text_points_at_files_that_exist():
    stale = []
    for path in _agent_text_files():
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for ref in re.findall(r"`((?:docs|\.codex|\.claude)/[^`\s<>*]+\.md)`", line):
                if not (ROOT / ref).exists():
                    stale.append(f"{path.relative_to(ROOT)}:{number}: {ref}")
    assert not stale, "Agent instructions name files that no longer exist:\n" + "\n".join(stale)


def test_agent_text_names_skills_that_exist():
    names = _skill_names()
    stale = []
    for path in _agent_text_files():
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for name in re.findall(r"\$([a-z]+(?:-[a-z]+)+)\b", line):
                if name not in names:
                    stale.append(f"{path.relative_to(ROOT)}:{number}: ${name}")
    assert not stale, "Agent instructions name skills that no longer exist:\n" + "\n".join(stale)
