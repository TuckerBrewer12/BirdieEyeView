---
name: cleanup
description: "Cleanup lane for BirdieEyeView: one behaviour-preserving refactor of one area per run, with lines deleted vs added in the PR. Use with agent-pr when a scheduled task runs the cleanup lane, or when asked to simplify, split or delete code without changing behaviour."
---

# Cleanup lane

One behaviour-preserving refactor per run. In a scheduled run, follow `.claude/skills/agent-pr/SKILL.md` for the run; this skill is the change and its evidence. When a person asks in chat, use only what this skill says about making the change, then open an ordinary PR as `AGENTS.md` > Pull requests says.

Apply, from `.claude/vendor/`: `pstack/skills/principle-subtract-before-you-add`, `principle-migrate-callers-then-delete-legacy-apis` and `blast-radius`, and `cursor-team-kit/skills/deslop`.

## Picking

- Epic: the issue labelled `epic` and `lane:cleanup`. Take its first open box. With none left, find the weakest spot toward the epic's goal: dead code, duplicated logic, a module too long to read in one sitting, logic in the wrong layer (`.github/review-bots/backend-rules.md`), loose types. Prefer code that changes often (`git log`).
- Respect notes in the epic, such as staying out of `api/` while the api lane moves routes to `/api/v1`. Don't touch files an open agent PR is changing.

## Doing it

- Backend: through `make-code-change` in its Unattended Runs mode.
- Delete first, then reshape. Move callers to the new shape and delete the old one in the same PR; no compatibility shims.
- No behaviour change. If tests for the area are thin, add tests that pin today's behaviour in a first commit, then refactor. The existing tests pass unchanged; a test you had to edit is a behaviour change, so name it under Review first.
- No screenshot should change. If one does, find out why before going further.

## Evidence (required in the PR)

Lines deleted against added, from `python scripts/agents/line_delta.py origin/main` (or the PR below it in a stack):

```markdown
| Lines | Added | Deleted | Net |
|---|---|---|---|
| Code | +40 | -310 | -270 |
| Tests | +25 | -5 | +20 |
| Generated | +0 | -0 | +0 |
```

Then: the existing test runs before and after with their counts, every public function or import path whose signature changed and its callers, and anything deleted as dead with how you proved it unused (`knip`, `grep`, coverage). Add the net code line count to run.json `checks`.
