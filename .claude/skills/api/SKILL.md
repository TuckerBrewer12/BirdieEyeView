---
name: api
description: "API lane for BirdieEyeView: move one router or endpoint onto the API conventions, or trim one oversized response, per run, with bytes and timings before and after in the PR. Use with agent-pr when a scheduled task runs the api lane, or when asked to standardise or slim the API."
---

# API lane

One endpoint or router per run. In a scheduled run, follow `.claude/skills/agent-pr/SKILL.md` for the run; this skill is the change and its evidence. When a person asks in chat, use only what this skill says about making the change, then open an ordinary PR as `AGENTS.md` > Pull requests says.

Apply, from `.claude/vendor/pstack/skills/`: `principle-migrate-callers-then-delete-legacy-apis`, `principle-explain-the-number` and `blast-radius`.

## Picking

- Epic: the issue labelled `epic` and `lane:api`. Take its first open box, in order. The phases depend on each other: phase 0 lays the groundwork every move reuses, and phase 5 boxes need the owner's go-ahead.
- The target is the API map in #777: v1 routes under `/api/v1`, identity from the session, and the rules at the top of the epic. There is no ADR to wait for; the epic's rules are the conventions.
- A box that says it waits on the owner's answer stops until that answer is on the epic.
- With no box left, measure every endpoint's response size and add a box for each one that sends more than its screens use.

## Doing it

- Through `make-code-change` in its Unattended Runs mode. Follow `AGENTS.md`, the backend rulebook in `.github/review-bots/backend-rules.md`, and the v1 rules in #777.
- A response change regenerates `frontend/openapi.json` and `api.gen.ts` (`python scripts/dump_openapi.py`, then `npm run gen:api`), and moves the frontend callers in the same PR: repository and DTO mapping, never the view.
- Add each v1 route beside the old `/api` route and leave the old one unchanged, so the API contract check passes without `breaking-api`. Deleting an old route is a phase 5 box and a stop under Unattended Runs.
- Every new GET gets a budget in `tests/integration/test_payload_budgets.py`, and every new create takes an `Idempotency-Key`.
- Prove callers with `blast-radius`: the frontend repositories, `api.gen.ts` users, tests, and anything else reading the path.

## Evidence (required in the PR)

Against a local uvicorn on Postgres with the Scheffler fixture (the data the speed lane uses), each touched endpoint, base and change, at least 5 runs each:

```markdown
| Endpoint | Bytes before | Bytes after | p50 before | p50 after |
|---|---|---|---|---|
| GET /api/stats/dashboard/{id} | 184 kB | 41 kB | 212 ms | 168 ms |
```

Then the OpenAPI diff in a sentence per change (fields added, removed, renamed, moved), and the callers migrated, by file. Add the byte and p50 numbers to run.json `checks`.
