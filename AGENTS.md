# AGENTS.md

How to work in this repository. Every coding agent reads this file: Codex and Cursor read it directly, and Claude Code reads it through `CLAUDE.md`, a symlink to it. Keep one copy.

## The app

BirdieEyeView turns a photo of a paper golf scorecard into a round, then tracks rounds, courses, a WHS handicap and stats.

- **Backend:** FastAPI, asyncpg, Pydantic v2 (Python 3.13). Scanning is Mistral OCR, a Gemini table merge, then plain-code parsing and assembly. Course data comes from GolfCourseAPI.
- **Frontend:** React, TypeScript, Vite, Tailwind, React Query, D3 for charts, Capacitor for the native shell.
- **Database:** PostgreSQL with the `courses` and `users` schemas.

`docs/` is the map. Read the guide for the area you are changing before you change it:

| Area | Guide |
|---|---|
| How it fits together | `docs/architecture.md` |
| `api/`, `services/`, `models/`, `analytics/`, `database/`, scanning, `tests/` | `docs/backend/<area>.md` |
| Frontend structure, the kit, each page | `docs/frontend/` |
| Conventions | `docs/practices/` |
| Measuring a speed change | `docs/practices/performance.md` |
| Review bots | `.github/review-bots/README.md` |

## Commands

```bash
# Backend (port 8000); needs a .env, see .env.example
source .venv/bin/activate && uvicorn api.main:app --reload
pip install -r requirements-dev.txt        # the app and its test tools; production installs requirements.txt only

# Frontend (port 5173)
cd frontend && npm install && npm run dev
```

Checks, narrowest first:

```bash
.venv/bin/python -m pytest -q tests/test_<area>.py
.venv/bin/python -m pytest -q --ignore=tests/integration
.venv/bin/ruff check .
.venv/bin/python scripts/ci/dead_code.py       # needs vulture==2.16
for c in scripts/ci/check_*.py; do .venv/bin/python "$c"; done
.venv/bin/python scripts/ci/dead_code.py   # vulture==2.16, which CI's lint job installs

cd frontend
npm test                      # Vitest
npm run lint && npm run typecheck
npm run build && npm run size  # gzip bundle budget
npm run test:ui         # Playwright flows
npm run test:screenshots      # Playwright looks
```

- `tests/integration` needs `TEST_DATABASE_URL` pointing at a disposable database; it drops the schemas.
- After a mutation check (breaking code to prove a test catches it), delete `__pycache__` folders before rerunning: a stale `.pyc` survives when the restored file has the same size and modification second.
- Run Playwright locally with `--workers=1` and only the specs you changed; CI runs the full suite.
- Screenshot baselines are the renders of CI's Playwright image, so a local screenshot run doesn't match them, on Linux too (fonts differ); CI checks looks. To check a change locally, compare its failures with a run on its base. To refresh them, look at the failing run's diffs, then add the `update-screenshots` label to the PR: CI regenerates the baselines, commits them to the branch and checks them again.
- The live scan eval costs provider credits. Run it with the `run-scan-evals` or `run-quick-scan-eval` label on a PR.

Generated files are never edited by hand:

| Change | Then run | Generated |
|---|---|---|
| An API request or response model | `python scripts/dump_openapi.py` then `npm run gen:api` | `frontend/openapi.json`, `frontend/src/types/api.gen.ts` |
| `frontend/src/brand/theme/tokens.ts` | `npm run gen:tokens` | `frontend/src/brand/theme/tokens.gen.css` |

CI fails when either is stale.

Searching:

- macOS BSD `grep -E`, `git grep -E` and `sed` don't support `\b`: a search using it silently returns nothing. Use a short Python script or `git grep -w`.
- `-w` never matches a name with a leading `.`; to find method calls search `[.]name\(`.
- To find code's users, or every import to rewrite after a move, search every tracked file (`git ls-files`), `data/` and `scripts/` included, and every import form (`from x import y`, `import x.y as z`, `import x`).
- `rg` and Claude Code's Grep skip hidden folders (`.github/`, `.codex/`) by default; `git grep -n --untracked` searches every file git knows.

## Backend rules

- **Layers.** Routers check access, parse requests and map errors; they do no golf math. Workflows live in `services/`, golf rules and validation in `models/`, aggregate figures in `analytics/`, SQL in `database/repositories/`. A response is built in one place per resource (`api/round_responses.py`, `api/course_responses.py`, `api/*_responses.py`).
- **Every response is typed** by a `response_model`, which is how the frontend gets its types.
- **Partial data is normal.** Model fields are optional because scans are incomplete. Unknown, zero, omitted and explicitly cleared are different states; keep them apart from the form to the SQL.
- **One figure, one owner.** A golfer's rounds are loaded once, in one order, by `PlayerHistory` (`analytics/player_history.py`), which also owns the handicap index; every course handicap and net score starts from it through `analytics/handicap.py`. The best round is `analytics.best_rounds.best_round`: the lowest complete 18-hole round. Records count full rounds only. Good, bad or neutral is `analytics/verdicts.py`. Reuse these; never recompute one beside them.
- **Courses.** `user_id IS NULL` is a read-only master course; otherwise the course belongs to that user. A round can exist without a course: `par_played` and `handicap_played` live on each hole score, `course_name_played` on the round.
- **Migrations** are numbered SQL files in `database/migrations/`, applied by hand with no tracking table. `database/schema.sql` is the source of truth; change both, and follow `$schema-migration` (production check before a drop, deploy order, reverse SQL).
- **Settings.** Production code reads the environment only through `config.py` (`env_str`, `env_bool`, `env_int`, `env_float`), with the setting's name written in the call, so `scripts/ci/check_env_example.py` sees every setting in `.env.example`.
- **Auth.** An access token counts only while its `users.sessions` row exists: logout ends that session, a password reset ends all of them. Cookie-only POST/PUT/PATCH/DELETE must come from an origin in `CORS_ALLOW_ORIGINS` (403 otherwise); bearer requests are unaffected. The rate limiter counts a request as signed in only for a valid token, and `client_ip` reads `X-Forwarded-For` right to left behind a trusted proxy. Passwords are at most 72 UTF-8 bytes (bcrypt), hashed off the event loop.
- **Async.** Never block the event loop: no `requests`, no `time.sleep`, hash and process images off the loop. Ruff bans the obvious cases.
- **Errors.** Never send exception text to a client. A router never raises a 500: the app-wide handler logs the error, reports it to Sentry (`api/monitoring.py`) and answers generically. Every error reply is `{"detail", "code"?}` (`ErrorResponse`); a stored-data fault is `DatabaseFaultError` (500), never a client error.
- **Checks.** `scripts/ci/check_backend_conventions.py` flags exception text sent to clients, hard-coded hole counts, rounds read around `PlayerHistory`, docstrings, a router raising a 500, the environment read outside `config.py` or with a setting name not written in the call, a documented route with no `response_model`, request and response classes outside the schema modules, and `or 0` in `analytics/` and `models/`. `scripts/ci/dead_code.py` (vulture) fails on unused production code, and ruff's `S110` bans a silent `except: pass`. A rule lands with the fixes for everything it flags.

## Frontend rules

- **MVVM, one folder per page** under `frontend/src/pages/<name>/`: the view (`<Name>Page.tsx`), its view model (`use<Name>PageViewModel.ts`, screen state and wording only), query and mutation hooks (server state and cache), a repository (endpoint and DTO to domain mapping), `components/`, `previews/` and `tests/`. Copy `pages/rounds/` or `pages/courses/`.
- **The server owns golf figures.** The client formats and colours them and never recomputes them. The one exception is live totals for an unsaved edit or a scan under review (`Round.previewEdits`, `Round.fromScan` in `domain/round.ts`).
- **Shared code is portable.** `domain/`, `data/`, repositories and view models import nothing from `@/brand`, `react-router` or the DOM, so they can move to React Native later. ESLint enforces it.
- **Build from the kit** in `src/brand/` (`components/`, `charts/`, `theme/`). A generic piece another page will want goes in the kit, with a preview and a screenshot spec. Kit components take domain types, never DTOs.
- **Every design value is a token** in `src/brand/theme/tokens.ts`, used through its Tailwind utility (`bg-card`, `text-muted-foreground`, `text-score-birdie`) or `tokens.*` for SVG paint and motion. No hex, `rgb()`, raw palette classes (`text-gray-500`), arbitrary values (`text-[11px]`) or raw animation numbers. Dark mode comes from the tokens and `dark:` variants; `useTheme()` only reads and sets the preference.
- **Button colour means something.** Positive actions (Save, Add) are solid green (`default`), negative ones (Discard, Delete) solid red (`destructive`), and ways out (Cancel) neutral (`outline`, `ghost`). No red text-only or tinted buttons.
- **Formatting lives in `src/domain/`** (`format.ts`, `date.ts`, `score.ts`, `course.ts`). A date-only string is a calendar day, never UTC midnight.
- **No mocks.** Tests use `Fake*` doubles from `src/testing/`, never `vi.fn` or `vi.mock`. Pages are tested through a Playwright robot against `FakeBackend`: UI tests for behaviour, screenshot specs for looks.
- **The repo's lint rules** (`frontend/eslint/`: `golf/*`, `kit/*`, `specs/*`) name the kit piece, token or helper to use instead. A new rule lands with the fixes for everything it flags: no exemption lists, and no `eslint-disable` without a reason.
- `scripts/ci/check_frontend_conventions.py` checks that every kit component has a preview and a screenshot spec, every page a robot with screenshot specs and UI tests, and every view model a test.

## Comments

Write code that needs no comments. Names, types and small functions carry the meaning. The No Comments Bot applies pstack's `no-comments` skill to every PR and deletes added comments that break these rules, so writing them only adds churn.

A comment may stay only if it is:

- a legal or license header;
- a gotcha forced by something we cannot change (a vendor, browser, driver or protocol quirk), stated in one line;
- an issue or RFC link for a constraint the code cannot express;
- a tool directive (`noqa`, `type: ignore`, `eslint-disable` with its reason, `@ts-expect-error`, `prettier-ignore`), or a script's usage and env lines.

Everything else goes, including `/** */` doc comments: nothing here is a public API, so a method or export never needs one. Also gone: narration of what the next line does, section banners, commented-out code, TODOs without an issue, Python docstrings, and `IMPORTANT` / `do not remove` warnings the code does not prove. If code in our own repo is surprising enough to need a comment, rename, extract, type or redesign it until it isn't. Don't explain it. A long justification for a workaround means the workaround should go. Never shorten a bad comment; delete it.

## Pull requests

- Branch from `main` and open PRs against `main`, unless asked for a stack: then each PR targets the branch of the one below it and its **What?** opens with "Stacked on #N". The description is two sections, **What?** and **Why?**, and nothing else besides the template's size box.
- Keep a PR under 500 changed lines; generated files and images don't count. The `PR size` check fails above that. Split the work; when it truly can't be split, say why under **Why?** and tick "Over 500 lines on purpose" or add the `large-pr` label.
- The `API contract` check fails when `frontend/openapi.json` changes in a way that breaks installed app builds (a removed route or response field, a newly required request field; full list in `docs/backend/api.md`). Add the new shape beside the old one; only the owner's go-ahead, as the `breaking-api` label, lets such a change through.
- After every push, wait for CI and the review bots (Brand Kit, MVVM, UI Test Checker, Backend Rules, Code Review, Frontend coverage, No Comments). Fix what is right, reply on each thread with what you did or why you didn't, and repeat until they have nothing new. A check that also fails on `main` is inherited: say so rather than fixing it in an unrelated PR.
- The bots' fix PRs (`bot-fix/…`, labelled `skip-bots`) target your branch. Check one against the latest base before merging it; if it duplicates or conflicts with something already there, fix it on your branch and close it with a note.
- Keep behaviour-preserving cleanup separate from rule changes. A new backend dependency is pinned with `==`, with every package it pulls in (`pip freeze` lists them): runtime packages in `requirements.txt`, test tools in `requirements-dev.txt`. `scripts/ci/check_requirements_pinned.py` checks both.

## Keeping this file current

Edit this file when a rule, command or responsibility changes, and the `docs/` guide for the area alongside it. Keep it to rules and pointers: what a module does belongs in `docs/`, and the code is the source of truth for details.

## Agent lanes

Scheduled agents work the checkboxes of the `epic` issues, one box per run. Each run opens a sub-issue of the epic for its box, and its PR closes that sub-issue. They follow `.claude/skills/agent-pr/` and their lane's skill in `.claude/skills/<lane>/`. Their PRs carry the labels `agent` and `lane:<lane>`. They are the one exception to the two-section description: after **Why?** they add **Review first**, **Evidence** and, when stacked, **Stack**. Each lane's skill fixes what its evidence is: timings before and after for speed, lines deleted against added for cleanup, screenshots for design. Review them like any PR; the lane's next run answers the comments. The open-source skills they build on are vendored in `.claude/vendor/`.

## Agent skills

### Workflow skills

Workflow skills live in `.codex/skills/<name>/SKILL.md`, plain Markdown any agent can follow. Codex discovers them there and Claude Code through the pointers in `.claude/skills/`; any other agent reads the `SKILL.md` before starting the task it covers.

| Skill | Use it to |
|---|---|
| `make-code-change` | implement a backend feature, larger fix or refactor end to end: recon, plan, user approval, implementation, docs. It follows the next four in order. |
| `codebase-recon` | map the files, callers, tests and risks of a change before planning it |
| `implementation-plan` | turn the recon into a written plan for the user to approve |
| `implementation-loop` | implement an approved plan, test it and review the result before reporting |
| `update-docs` | bring `docs/` and this file up to date after a change |
| `bug-fix` | fix one small, clear bug: reproduce it with a failing test, fix it, prove the test guards the fix; escalates to `make-code-change` for a contract, schema or product decision |
| `trace-impact` | find everything that uses code, a column, an endpoint or a field before changing, deleting or making a claim about it |
| `api-contract-change` | carry an API request or response change through the generated types, the frontend and both sides' checks |
| `schema-migration` | add, change or drop a table, column or index: find its users, check production before a drop, write and test the migration and `schema.sql`, order it with the code |
| `parser-eval` | measure scan accuracy per card before and after a change that can affect scan output; paid runs only with the user's go-ahead |
| `ship-pr` | commit, push or write the PR text, only when the user asks |
| `skill-retro` | turn corrections and misses into fixes in the right place after a pull request |

### Issue tracker

Issues live in this repo's GitHub Issues, through the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The default five: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `CONTEXT.md` and `docs/adr/` at the repo root, created when needed. See `docs/agents/domain.md`.
