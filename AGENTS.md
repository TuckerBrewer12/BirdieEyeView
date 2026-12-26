# AGENTS.md

BirdieEyeView turns a photo of a paper golf scorecard into a round, then tracks rounds, courses, a WHS handicap and stats. Backend: FastAPI, asyncpg, Pydantic v2 (Python 3.13). Frontend: React, TypeScript, Vite, Tailwind, React Query, Capacitor. PostgreSQL with the `courses` and `users` schemas.

## Checks

CI runs everything below; the scripts and lint messages say what to do. Run the narrowest first.

```bash
.venv/bin/python -m pytest -q --ignore=tests/integration   # tests/integration needs TEST_DATABASE_URL (a disposable DB)
.venv/bin/ruff check . && for c in scripts/ci/check_*.py; do .venv/bin/python "$c"; done
cd frontend && npm test && npm run lint && npm run typecheck && npm run test:ui -- --workers=1 <spec>
```

After changing an API request or response model: `python scripts/dump_openapi.py && (cd frontend && npm run gen:api)`. After `frontend/src/brand/theme/tokens.ts`: `npm run gen:tokens`. Never edit the generated files by hand. Screenshot baselines come from CI's image; refresh them with the `update-screenshots` PR label, not locally.

## Judgment the checks can't make

- Unknown, zero, omitted and explicitly cleared are different states; keep them apart from the form to the SQL.
- One figure, one owner. Rounds and the handicap index come from `PlayerHistory`; course handicaps and net scores from `analytics/handicap.py`; good/bad verdicts from `analytics/verdicts.py`. Reuse the owner, never recompute beside it. The server owns golf figures; the client formats them.
- A course with `user_id IS NULL` is a read-only master course.
- Python reads every scan first. Gemini gets one try at stitching the table, only when `services/scan_stitching.py` finds it broken, and its answer is kept only when it reads better. It must never swap the golfer or lose a value already read.
- Migrations are numbered SQL files applied by hand; change `database/schema.sql` with them, and check production before dropping anything.
- Frontend pages are MVVM, one folder per page: copy `pages/rounds/`. Build from the kit in `src/brand/`; a generic piece goes in the kit with a preview and a screenshot spec.
- Button colour means something: positive actions solid green (`default`), destructive ones solid red (`destructive`), ways out neutral (`outline`, `ghost`).
- Write code that needs no comments. One `//` line is allowed for a gotcha forced by something we can't change.
- Paid scan evals and anything touching production need the user's go-ahead.

## Pull requests

Branch from `main`; describe the change under **What?** and **Why?**. Keep a PR under 500 changed lines (the `PR size` check); when it truly can't be split, say why and tick "Over 500 lines on purpose". After each push, wait for CI and the review bots, fix what is right, and reply on each thread. A check that also fails on `main` is inherited: say so rather than fixing it in an unrelated PR.

## Skills and agent lanes

Workflow skills are in `.codex/skills/` (Claude Code finds them through `.claude/skills/`); each `SKILL.md` says when it applies. Use `schema-migration` for any schema change and `parser-eval` before and after any change that can affect scan output.

Scheduled agents work the checkboxes of the `epic` issues, one box per run, following `.claude/skills/agent-pr/` and their lane's skill in `.claude/skills/<lane>/`. Their PRs carry the labels `agent` and `lane:<lane>` and add **Review first**, **Evidence** and, when stacked, **Stack** after **Why?**.
