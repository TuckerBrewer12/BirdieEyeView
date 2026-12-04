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
- Migrations are numbered SQL files applied by hand; change `database/schema.sql` with them, and check production before dropping anything.
- Frontend pages are MVVM, one folder per page: copy `pages/rounds/`. Build from the kit in `src/brand/`; a generic piece goes in the kit with a preview and a screenshot spec.
- Button colour means something: positive actions solid green (`default`), destructive ones solid red (`destructive`), ways out neutral (`outline`, `ghost`).
- Write code that needs no comments. One `//` line is allowed for a gotcha forced by something we can't change.
- Paid scan evals and anything touching production need the user's go-ahead.

## Pull requests

Branch from `main`; describe the change under **What?** and **Why?**. After each push, wait for CI and the review bots, fix what is right, and reply on each thread.
