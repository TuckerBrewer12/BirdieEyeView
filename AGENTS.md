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
- One figure, one owner. Rounds and the handicap index come from `PlayerHistory`; course handicaps and net scores from `analytics/handicap.py`; good/bad verdicts from `analytics/verdicts.py`. Before you write a min, max, rank, filter, label or number format, search `analytics/`, `services/` and `frontend/src/domain/` for the function that already does it, and call that. The server owns golf figures; the client formats them.
- A course with `user_id IS NULL` is a read-only master course.
- Migrations are numbered SQL files applied by hand; change `database/schema.sql` with them, and check production before dropping anything.
- Frontend pages are MVVM, one folder per page: copy `pages/rounds/`. Build from the kit in `src/brand/`; a generic piece goes in the kit with a preview and a screenshot spec.
- Page models and view models return values, enums and commands. The view picks colour, tone and wording from them, so no model field says how something is painted.
- A change to how something looks, or to a state no screenshot shows yet, gets a `*.screenshot.spec.ts` capture. A `*.ui.spec.ts` test is for behaviour: tapping, typing, saving, navigating.
- In async code, hashing, image work, compression and other CPU work goes through `asyncio.to_thread`.
- Button colour means something: positive actions solid green (`default`), destructive ones solid red (`destructive`), ways out neutral (`outline`, `ghost`).
- Write code that needs no comments or docstrings. One comment line is allowed for a gotcha forced by something we can't change.
- Paid scan evals and anything touching production need the user's go-ahead.

## Commits

Every commit, in every kind of session, ends with this line. Keep any attribution line your session adds; it doesn't replace this one.

```
Co-Authored-By: Tucker Brewer <143296271+TuckerBrewer12@users.noreply.github.com>
```

## Pull requests

Branch from `main`. Describe the change under **What?** and **Why?**, starting What? with one sentence a reader who opens nothing else would need: moved, renamed, added, fixed. Then only what the diff can't show: about 60 words in all for a small change, 200 for a large one, never a list of files or functions. Keep a PR under 500 changed lines (the `PR size` check); when it truly can't be split, say why and tick "Over 500 lines on purpose". After each push, wait for CI and the review bots, fix what is right, and reply on each thread. A check that also fails on `main` is inherited: say so rather than fixing it in an unrelated PR.

Merge or close a PR only when Tucker says to merge or close that PR. A question about it, or "if it's good", asks for your review and recommendation.

## Skills and agent lanes

Workflow skills are in `.codex/skills/` (Claude Code finds them through `.claude/skills/`); each `SKILL.md` says when it applies. Use `schema-migration` for any schema change and `parser-eval` before and after any change that can affect scan output.

Scheduled agents work the checkboxes of the `epic` issues, one box per run, following `.claude/skills/agent-pr/` and their lane's skill in `.claude/skills/<lane>/`. A PR someone asks for in chat is not a lane PR, even when it fixes an epic's box: plain title, no `agent` or `lane:` label. Lane PRs carry the labels `agent` and `lane:<lane>` and add **Review first**, **Evidence** and, when stacked, **Stack** after **Why?**.
