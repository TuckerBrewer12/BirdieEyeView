---
name: api
description: "API lane for BirdieEyeView: move one router or endpoint onto the API conventions, or trim one oversized response, per run, with bytes and timings before and after in the PR. Use with agent-pr when a scheduled task runs the api lane, or when asked to standardise or slim the API."
---

# API lane

One endpoint or router per run. Follow `.claude/skills/agent-pr/SKILL.md` for the run; this skill is the change and its evidence.

Apply, from `.claude/vendor/pstack/skills/`: `principle-migrate-callers-then-delete-legacy-apis`, `principle-explain-the-number` and `blast-radius`.

## Picking

- Epic: the issue labelled `epic` and `lane:api`. Take its first open box, in order: the conventions ADR comes first, and the router moves wait for it.
- The ADR is a human decision. The lane may draft it as a PR adding `docs/adr/` (one file), listing each choice with the options and a recommendation, but it does not start a router move until that PR has merged.
- With no box left, measure every endpoint's response size and add a box for each one that sends more than its screens use.

## Doing it

- Through `make-code-change` in its Unattended Runs mode. Follow `AGENTS.md`, the backend rulebook in `.github/review-bots/backend-rules.md`, and the ADR once it exists.
- A response change regenerates `frontend/openapi.json` and `api.gen.ts` (`python scripts/dump_openapi.py`, then `npm run gen:api`), and moves the frontend callers in the same PR: repository and DTO mapping, never the view.
- Removing or renaming a field outside the versioned path is a stop under Unattended Runs. Until `/api/v1` exists, add the new shape beside the old one and leave the old path for a later box.
- Prove callers with `blast-radius`: the frontend repositories, `api.gen.ts` users, tests, and anything else reading the path.

## Evidence (required in the PR)

Against a local uvicorn on Postgres with the Scheffler fixture (the data the speed lane uses), each touched endpoint, base and change, at least 5 runs each:

```markdown
| Endpoint | Bytes before | Bytes after | p50 before | p50 after |
|---|---|---|---|---|
| GET /api/stats/dashboard/{id} | 184 kB | 41 kB | 212 ms | 168 ms |
```

Then the OpenAPI diff in a sentence per change (fields added, removed, renamed, moved), and the callers migrated, by file. Add the byte and p50 numbers to run.json `checks`.
