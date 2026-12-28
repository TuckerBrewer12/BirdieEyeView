---
name: recall
description: "Project-specific bug pattern workflow for the Golf ScoreCard app. Use when the user asks to recall past bugs, look through past threads, reviews or pull requests for repeated mistakes, find bug patterns, or turn past review findings into lint rules. Gathers every past Codex and pull request finding, correction and error, groups the ones with one root cause, and proposes a tested lint rule, or a better guard where lint can't see the bug, for approval before anything is written. For the misses of one session use skill-retro instead."
---

# Recall (Claude Code wrapper)

Read and follow `.codex/skills/recall/SKILL.md`. That file is the single source of truth for this workflow; this wrapper only makes it discoverable in Claude Code.

Differences for Claude Code:

- `$<skill-name>` means `.codex/skills/<skill-name>/SKILL.md`; read that file before starting the phase.
- Use the session's scratchpad directory for rule prototypes.
- Ask approval questions in plain text, and stop until the user answers.
- Apply any "Continuous Skill Improvement" edits to the `.codex/skills/` file, never to this wrapper.
