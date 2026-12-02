# AGENTS.md

This file provides guidance to Codex when working with code in this repository. It is CLAUDE.md under another name: change CLAUDE.md and copy it here (`tests/test_agent_docs.py` checks they match).

## Project Overview

Full-stack golf scorecard app. Scans physical scorecards via LLM and tracks rounds, courses, and player statistics.

- **Backend**: FastAPI + asyncpg + Google Gemini (Python)
- **Frontend**: React + TypeScript + Vite + Tailwind CSS
- **DB**: PostgreSQL with schemas `courses` and `users`

## Setup & Dependencies

```bash
# Backend
pip install -r requirements.txt   # pydantic, google-genai, python-dotenv, asyncpg, fastapi, uvicorn
pip freeze > requirements.txt     # run before pushing new dependencies

# Frontend
cd frontend && npm install
```

Requires a `.env` file with `GOOGLE_API_KEY` for LLM extraction.

## Running

```bash
# Backend (port 8000)
source .venv/bin/activate && uvicorn api.main:app --reload

# Frontend (port 5173)
cd frontend && npm run dev
```

DB default: `host=localhost port=5432 database=golf_scorecard` (no DATABASE_URL in .env)

## Running Tests

```bash
python -m unittest tests.test_llm.TestScorecardExtraction.test_example_scorecard      # full extraction
python -m unittest tests.test_llm.TestScorecardExtraction.test_scores_only_extraction  # scores-only
python -m unittest tests.test_llm.TestScorecardExtraction.test_smart_with_null_repo    # SMART strategy
```

## Searching & Checks

- macOS BSD `grep -E`, `git grep -E` and `sed` don't support `\b`: a search using it silently returns nothing. Use a short Python script (or `git grep -w`).
- `-w` never matches a name with a leading `.`; to find method calls search `[.]name\(`.
- To find code's users, or every import to rewrite after a move, search every tracked file (`git ls-files`), `data/` and `scripts/` included, and every import form (`from x import y`, `import x.y as z`, `import x`).
- `rg` and Claude Code's Grep skip hidden folders (`.github/`, `.codex/`) by default; `git grep -n --untracked` searches every file git knows.
- After a mutation check (breaking code to prove a test catches it), delete `__pycache__` folders before rerunning: a stale `.pyc` survives when the restored file has the same size and modification second.

## Skills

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

## Architecture

### `models/` — Pydantic v2 domain models

All models inherit from `BaseGolfModel` (in `base.py`), which provides `validate_assignment=True` and an `update_field()` method for safe field updates with error messages.

**Composition chain:** `User` → `Round` → `HoleScore` (scores) + `Course` → `Hole` + `Tee`

- **Hole** — single hole: par (3-6), handicap (1-18)
- **Tee** — tee box: color, slope/course ratings, per-hole yardages dict with validation
- **Course** — full course: contains ordered lists of Holes and Tees. Has `get_par()`/`get_tee()`/`get_hole()` accessors and front/back nine par properties
- **HoleScore** — one player's score on a hole: strokes, putts, fairway/GIR stats. Validates putts ≤ strokes. Has `to_par(par=None)` and `get_score_type()` — both fall back to `self.par_played` when no par is passed
- **Round** — complete round: references an optional Course + tee_box color string. Contains ordered HoleScores. Has `get_par()` (sums `par_played` when no course), `get_hole_par(n)`, `total_to_par()`, and score-type calculation methods
- **UserTee** — user-owned tee config linked to an optional master course (`models/user_tee.py`)
- **User** — golfer: handicap (-10 to 54), `scoring_goal` (optional integer target score), contains Rounds

**Key design decisions:**
- All fields are `Optional` to handle incomplete/partial scanned data
- Lists (holes, tees, hole_scores) are stored sorted by hole number
- "Get or calculate" pattern: methods like `get_par()`, `get_total_putts()` return the stored value if set, otherwise calculate from child objects
- `hole_id` on `hole_scores` is NULLABLE — rounds can exist without a linked course row
- `par_played` / `handicap_played` stored directly on each `hole_score` (self-contained round)
- `course_name_played` stored on `rounds` for display when `course_id IS NULL`

### `llm/` — Scorecard extraction via Google Gemini

Three extraction strategies (`llm/strategies.py`):
- **FULL** (default) — extracts everything from a scorecard image (course, tees, holes, scores)
- **SCORES_ONLY** — extracts only player scores when course is already known
- **SMART** — identifies course name first (using fast Flash model), looks up in DB, then uses SCORES_ONLY if found, else falls back to FULL

Key files:
- `scorecard_extractor.py` — `extract_scorecard()` public API, Gemini calls, model building
- `prompts.py` — prompt templates + Pydantic models for raw LLM JSON responses
- `strategies.py` — `ExtractionStrategy` enum, `CourseRepository` protocol
- `confidence.py` — per-field confidence scoring from LLM extraction

### `services/` — Business logic layer

- `scan_service.py` — reviewed-save orchestration: validates the selected course and round, verifies provider-picked course data, and saves course and round in one transaction; rejected saves write nothing.
- `scan_ocr.py` — OCR and table-merge orchestration; caps cleaned provider text before the paid merge and caps the merged result with `MAX_OCR_TEXT_CHARS`.
- `scan_assembly.py` — parsed rows to round payloads, typed `ScanNote` issues and confidence. Known courses use hole identity and declared layout; unknown-course total par requires all 18 pars. Invalid strokes become unknown with a review note; a breakdown conflict lowers present strokes confidence to medium; a sign correction keeps its note at high confidence. No API imports.

### `api/` — FastAPI routers

- `routers/scan.py` — `POST /api/scan/ocr`, `POST /api/scan/extract` (typed `ScanResponse`) and `POST /api/scan/save`. Owns request checks, course access, HTTP errors, course handicaps and review-note wording from `api/messages.py`; delegates OCR and assembly to `services/scan_ocr.py` and `scan_assembly.py`, and reviewed saving to `ScanService`, which takes a `ReviewedScan` from `SaveRoundRequest.to_reviewed_scan()` after the router checks the course's access (unknown 404, another golfer's 403); the request's `user_id` is deprecated and ignored. Oversized provider or merged text gets 422 on both OCR routes. The frontend rings non-high strokes amber but does not display `fields_needing_review` text.
- `routers/courses.py` — GET/POST/PUT + clone endpoint. `user_id IS NULL` = master/global course; `user_id IS NOT NULL` = user-owned custom course. Checks access and maps errors only: `course_responses.py` builds the replies and `CreateCourseRequest.to_course()` the new course. A `par` edit is 422 when the holes have pars (`Course.par_from_holes`); a provider-ID conflict is its own 409; clone returns your existing exact copy, never a similar course. The list puts the courses you've played first.
- `routers/rounds.py` — GET/PUT/DELETE for rounds and hole scores. An edit merges sent fields with stored values through `HoleScore.with_edits` and is atomic (`round_repo.edit_round`); linking a course runs in `services/round_service.py` in one transaction, rolling back gap fills if the round disappears
- `routers/auth.py` — register, verify, login, logout, reset; workflows in `services/auth_service.py`, with access tokens, password hashing and one-time link tokens in `services/auth_tokens.py` and session cookie settings in `api/auth_utils.py`. Environment settings are parsed with `config.py` (`env_bool`, `env_int`, `env_float`; call them by bare name so `scripts/ci/check_env_example.py` sees each setting). The rate-limit middleware counts a request as signed in only for a valid token, and `client_ip` reads `X-Forwarded-For` right to left behind a trusted proxy. A token counts only while its `users.sessions` row exists: logout ends that session, a password reset ends all of them. Cookie-only POST/PUT/PATCH/DELETE must come from an origin in `CORS_ALLOW_ORIGINS` (403 otherwise); bearer requests are unaffected. Passwords are at most 72 UTF-8 bytes (bcrypt), hashed off the event loop.
- `routers/users.py` — user management + user tee CRUD (`/api/users/{id}/tees`, through `services/user_tee_service.py`) and friendships; `UpdateUserRequest` accepts `scoring_goal`; a user is sent as `UserResponse` (the profile, no rounds). Self-only routes use `get_self`. A tee `PUT` keeps omitted fields and clears `null` ones; linked tees can't have yardages outside the course's holes. Friendship replies never carry emails (`api/friendship_responses.py`); requests take a friend code; a block is invisible to the blocked person; `DELETE /me/friends/{id}` unfriends, cancels, clears a decline (the decliner) or unblocks (the blocker); the declined person can't block or remove a decline, so only the decliner can reopen it.
- `routers/stats.py` — player analytics endpoints; includes `GET /{user_id}/goal-report` and `GET /{user_id}/benchmark`. Each route checks access, loads the golfer's `PlayerHistory` once and hands it, or a window of it, to a builder (`api/dashboard_responses.py`, `analytics_responses.py`, `goal_responses.py`, `course_analytics_responses.py`); it does no golf math and never orders rounds itself. Self-only routes take the signed-in golfer through `get_self` (`api/dependencies.py`, 403 for anyone else, friends included); analytics also lets accepted friends in.
- `api/request_models.py` — shared Pydantic request/response models
- `api/round_responses.py` — `round_summary()` / `round_list()` / `round_detail()`: the one place a round's response is built. Every round endpoint (list, detail, update, link-course, dashboard) returns the figures the `Round` model works out (score, par, to-par against the holes played, nine totals plus each nine's par/to-par/putts/GIR/yards, putts, GIR, yards, `holes_played`, per-hole par/handicap/yardage/to-par/`kind`/`three_putt`/`running_to_par` (a list's holes carry `kind` and `running_to_par`), `score_counts`); the frontend displays them and does not recompute them. The list carries each round's `best_rank` and `worst_rank` (complete 18-hole rounds by gross score, best or worst first; nine-hole and incomplete rounds have no rank; `analytics.best_rounds.best_round_ranks` / `worst_round_ranks`), and the detail the signed-in golfer's `course_handicap` and `net_score`.
- `api/course_responses.py` — `course_detail()`: the one place a full course's response is built (`GET /courses/{id}` and a round's `course`). Its tees come longest first, ties by colour (`Course.tees_by_length()`, which the course list's tee colours follow too); the frontend keeps that order. It carries the figures the `Course`/`Tee` models work out: par, front/back nine par, and per tee its total and nine yardages (null until every hole in the nine has a value) and the signed-in golfer's `course_handicap` off it.
- `analytics/player_history.py` — `PlayerHistory`: a golfer's rounds, loaded once from the round repository (`PlayerHistory.load(db.rounds, user)`), and the one place their order is decided: by date, same-day rounds in the order they were saved, undated last. `window(limit=, course_id=, since=)` gives the newest rounds a filter allows (`course_id="home"` is the home course, empty without one; `timeframe_start` turns `ytd`/`1y` into `since`) as a `RoundWindow` with the rounds oldest first and newest first. It owns `handicap_index`: the golfer's own index from their full history and seed/reset (the best of the latest 20 eligible differentials; `analytics.handicap.player_index_window`); `handicap_rows(rounds)` gives each round its row of the trend over the whole history, and `index_rounds` the rounds the index can count. It is the one index every screen shows: the dashboard's and analytics' `handicap_index` (analytics keeps it whatever the course or timeframe filter), and the last point of the handicap trend (`player_handicap_trend`: the index after each round). Every course handicap and net score starts from it — round detail, course tees, scanned tees (`POST /scan/extract`) and the analytics net-score trend — through `analytics/handicap.py` (`course_handicap`, `round_course_handicap`, `round_net_score`), so one round shows one net score everywhere. Each differential uses a complete 18-hole round and a tee rating covering the holes played, falls back to score minus par when there is no rating, and is rounded to a tenth with .5 up. Nine-hole rounds do not count towards the index until WHS expected score is implemented. A complete nine gets a course handicap and net score from half the index and a rating explicitly covering those nine holes.
- One best round: `analytics.best_rounds.best_round` (the round list's `best_rank` 1: the lowest gross score among complete 18-hole rounds, `None` without one) is the dashboard's `best_round`, analytics' `kpis.best_round`, the course page's and course list's best and Profile's peak game; `best_rounds.worst_round` is the course page's worst. Records set by a round's total (lowest/highest round, fewest putts, most greens, score/putt/GIR breaks, first round under par, the goal report's `lowest_score`) count full rounds only (`best_rounds.full_rounds`).
- `api/course_analytics_responses.py` — `course_analytics()`: `GET /stats/course-analytics/{user}/{course}` as a typed `CourseAnalyticsResponse`. Carries the player's rounds at the course (newest first), their record there (`best_rounds.course_record`: rounds played, last played, the average and its to par over complete 18-hole rounds only, and the best and worst round's ids), the rounds' score trend (the rounds the record counts, with five-round averages), one row a hole (`holes.course_hole_stats`: average score and to par, its `difficulty_rank` (1 the hardest, which "Hardest first" orders by), the score's spread, greens, putts with a good/bad/neutral `putts_verdict` against two a hole, and score mix), and the average to par and greens summed by nine (`hole_to_par_front_nine`/`_back_nine`/`_total`, `gir_front_nine`/`_back_nine`/`_total`, the scorecard's Out/In/Tot). The course list (`GET /courses`, and `GET /courses/search?include_record=true`) sends each course's tee colours, longest first, and the same record's rounds, average and best score, read from the light round summaries of every round at the listed courses (`get_round_summaries_for_user(course_ids=…, limit=None)`), uncapped.
- `api/analytics_responses.py` — `analytics_response()`: `GET /stats/analytics/{user}` as a typed `AnalyticsResponse`, one model per section (KPIs, the headline, per-round trends with five-round averages, scoring breakdowns, handicap trend with `differential_status`, notable achievements). The page's marks come from the server: each par type against the next level's benchmark (`next_level_handicap`, `par_types`), the three hardest hole handicaps (`hardest`), a round's three or more three-putts (`costly`), each par's worst yardage band (`worst`), the putts a hole (`putts_per_hole`) and the tour's short game (`tour_short_game`). The goal report, round comparison and played courses are typed too (`GoalReportResponse`, `RoundComparisonResponse`, `PlayedCourseResponse`).

**API endpoints:**
- `POST /api/scan/extract` — run LLM extraction on uploaded image
- `POST /api/scan/save` — save extracted round (accepts `course_holes: [{hole_number, par}]`)
- `GET/POST /api/courses` — list/create courses (`?user_id=` for custom)
- `PUT /api/courses/{id}` — update course (403 on master courses; 422 for `par` when the holes have pars)
- `POST /api/courses/{id}/clone` — clone master to user-owned copy
- `GET/PUT/DELETE /api/rounds/{id}` — round CRUD; PUT changes only the fields sent and recalculates `total_score`
- `GET/POST /api/users/{id}/tees` — list/create user tees
- `PUT/DELETE /api/users/{id}/tees/{tee_id}` — update/delete user tees
- `GET/POST /api/users/me/friends`, `PATCH/DELETE /api/users/me/friends/{id}` — list, request (by friend code), answer or block, and remove friendships
- `GET /api/stats/{user_id}/goal-report?limit=` — goal gap analysis + ranked savers, and each scored round marked met or not (`attempts`)
- `GET /api/stats/{user_id}/benchmark?against=handicap|friend&handicap=&friend_id=` — Profile's comparison: the benchmark's shape, each par type's gap and verdict against it, and each radar axis's verdict

### `database/` — Async PostgreSQL layer (asyncpg)

Two DB schemas: `courses` (courses, holes, tees, tee_yardages) and `users` (users, rounds, hole_scores, scorecard_scans, user_tees).

- `connection.py` — `DatabasePool` singleton for pool lifecycle
- `converters.py` — all row↔model conversion between DB rows and Pydantic objects
- `db_manager.py` — `DatabaseManager` facade composing repositories
- `sync_adapter.py` — `SyncCourseRepositoryAdapter` wraps async repo for sync `CourseRepository` protocol (uses `run_coroutine_threadsafe`; `loop` must be obtained BEFORE constructing the adapter)
- `repositories/course_repo.py` — course reads, creation and edits, `clone_course`, scan gap fill (`fill_course_gaps`, which keeps each rating's hole coverage) and verified updates, and the course list/search summaries; the fuzzy `find_course_by_name` (pg_trgm) is kept only for the `data/load_player_data.py` seeding script
- `repositories/user_repo.py` — CRUD for users
- `repositories/round_repo.py` — rounds and hole scores: create, full reads and the light summaries lists use, partial edits (`edit_round`), course linking and delete; nothing writes `users.scorecard_scans` any more (the table goes in step 10)
- `repositories/user_tee_repo.py` — CRUD for `users.user_tees`

**Schema source of truth:** `database/schema.sql`
**Migrations:** `database/migrations/` (incremental SQL files, 001–016; applied by hand, with no tracking table)
- 013: `main`'s course-name and location trigram indexes (they serve course search's `ILIKE`)
- 014: explicit domain context, coverage, ratings and golf bounds
- 015: scoped identities and stable history order
- 016: `users.sessions` (apply before deploying session checks)

**Custom course design:**
- `user_id IS NULL` = master/global course (read-only for regular users)
- `user_id IS NOT NULL` = custom course owned by that user
- Partial unique indexes replace old `UNIQUE(name, location)`:
  - `idx_courses_unique_master`: `(lower(name), location) WHERE user_id IS NULL`
  - `idx_courses_unique_user`: `(lower(name), location, user_id) WHERE user_id IS NOT NULL`

### `frontend/` — React + TypeScript + Vite

Every page is MVVM on the brand kit. Under `frontend/src/`:

- `pages/<kebab-name>/` — one folder per page: `<Name>Page.tsx` (the view), `use<Name>PageViewModel.ts` (screen state only), `<name>Repository.ts` (endpoint + DTO→domain mapping), `use<Thing>.ts` query/mutation hooks (server state, cache effects), `model.ts`/`present.ts` (shaping and wording), `components/` (page-only views), `previews/`, and `tests/` (screenshot specs, espresso flows through a `*.robot.ts`, view-model tests with `Fake*` doubles). `pages/rounds/` and `pages/courses/` are the models to copy.
- `data/` — queries, mutations and repositories more than one page shares (`useUser`, `useUpdateUser`, `useGoalReport`, `useAnalytics`, `useCourseSearch`, …) and `queryKeys`.
- `domain/` — golf types, words and formatting, and DTO→domain mapping. The one set of formatters lives here: `date.ts` (a date-only string is a calendar day, never UTC midnight), `format.ts` (`pluralize`, `formatPercent`, `formatOneDecimal`, `formatTwoDecimals`, `formatSigned`, `formatCount`, `formatScorecardFigure`), `score.ts` (`toParLabel`, `formatAverageToPar`, `formatAverageToParTenths`), `course.ts` (`formatCourseName`, `courseLabel`), `trend.ts` (`averageLine`, a trend's dashed average; `moveOf`, a figure's move as direction and amount), `benchmark.ts` (`handicapName`: 0 is "Scratch"). The server owns golf figures; the client never recomputes them.
- `brand/` — the kit: `components/`, `charts/`, `theme/` (tokens), with a preview and screenshot spec for each.
- `platform/` — web and native adapters (image compression, file preview, sharing, the Capacitor camera) the app passes in.
- `lib/` — transport only: the API client (`api.ts`), its base URL, the session token and user-facing error wording.
- `context/` — `AuthContext` and the theme provider.
- `testing/` — `Fake*` doubles, fixtures and Playwright helpers.

Shared code (`domain/`, `data/`, repositories, `*Model.ts`, view models) imports nothing from `@/brand`, `react-router` or the DOM; eslint enforces it.

---

## UI Design System

### Philosophy
Clean, minimal, data-first. Premium/professional feel — refined spacing, subtle motion, semantic colour. Not flashy; every visual element earns its place. Build from the kit in `src/brand/` before writing markup; a generic piece another page will want belongs in the kit.

### Colour
Every colour is a token in `src/brand/theme/tokens.ts`, used through its Tailwind utility. No hex, `rgb()`, `oklch()`, `color-mix()` or raw palette class (`text-gray-500`, `bg-white`) anywhere else.

- **Surfaces and ink:** `bg-background` (page), `bg-card` + `text-card-foreground`, `text-foreground`, `text-muted-foreground` (secondary text, captions), `bg-muted`, `bg-secondary`, `bg-accent`, `border-border`, `border-input`, `ring-ring`.
- **Brand:** `bg-primary` / `text-primary` / `text-primary-foreground` — forest green for primary actions, accents and section labels. `text-destructive` for errors and deletes.
- **Score kinds** (`eagle`, `birdie`, `par`, `bogey`, `double`, `triple`, `quad`) encode data: `text-score-<kind>` for ink, `bg-score-<kind>-base` + `text-score-<kind>-on-base` for a fill, `bg-score-<kind>-muted` for a wash. When the kind or to-par is only known at runtime use `scoreFillClass()`, `scoreOnFillClass()` or `toParTextClass()` from `@/brand/theme` inside the kit (a chart's small mark takes `toParMarkFill()`, where level is quiet ink rather than par's pale fill, and a server verdict paints with `verdictFill()`); a verdict on text is `tone` on `StatValue` (good, bad, neutral) or `verdictTextClass()`, the same pair `StatDelta` uses; a page colours a to-par with `ToParFigure` (`size="inherit"` takes the surrounding type, `label` words it: a tenth, a sentence).
- **Other families:** `bg-sidebar` + `text-sidebar-foreground` (the side rail), `bg-tee-<colour>` / `text-tee-<colour>-on` (through `TeeSwatch`), `bg-scan-row-<row>` (scorecard layout rows), and `tokens.color.chart.*` for chart chrome.

### Type and measures
- DM Sans (`font-sans`) and DM Mono (`font-mono`); the body font is set once in `index.css`.
- Type roles, not pixel sizes: `text-caption`, `text-meta`, `text-label`, `text-body-sm`, `text-body`, `text-title`, `text-hero`, `text-eyebrow` (see Brand tokens). The figure and heading roles (`text-figure*`, `text-hero`, `text-heading`, `text-display*`) are set through `StatValue` and `PageTitle`, not in a page. `tracking-*` (`tracking-stat`, `tracking-chip`, …) sits beside Tailwind's sizes. Tailwind's scale (`text-sm`, `p-4`, `gap-2`) is fine; arbitrary values (`text-[11px]`, `w-[54px]`) are not.
- Measures off the 4px scale are named: `rounded-card`, `rounded-surface`, `gap-tight`, `h-chart`, `w-preview`, `size-icon-xs`, `grid-cols-round-preview`, …
- Cards rest on the page with no rule: `Card` is `rounded-surface` (22px) with `shadow-surface`, a near and a far shadow (`--surface-shadow-near` / `-far`). Other shadows follow `--shadow`: `shadow-card` for a lift on hover, `shadow-hairline` under a pinned bar. Tailwind's `shadow-sm` / `-md` / `-lg` are wired to the same token, so they lift in dark mode too.

### Kit components
- **Page:** `PageTitle`, `PageHeader` (the bar pinned once the title scrolls off), `AppShell`.
- **Surfaces:** `Card` (`CardHeader`, `CardTitle`, `CardAction` (`wrap` drops it under the title in a narrow header), `CardContent`, …), `Sheet`, `ActionSheet` (a phone's list of actions, do one) and `PhotoSourceSheet` on it (Take Photo, Photo Library, Choose File; the file inputs are its own), `ActionBar` (a page's main actions: in line from `md`, pinned above the tab bar on a phone), `Dropzone` (a dashed box to drop a file on, with a button to choose one), `FileButton` (a button that opens the file picker), `Alert` (`AlertAction` sits at its end, wrapping under the message on a phone), `Collapse` / `Collapsible`.
- **Figures:** `Stat` (a figure and its label, `sm`–`xl`), `StatTile` (a label, value, move and line: `layout` card, strip for a row of tiles in one card, center), `ToParFigure` (`figure`, `stat`, `inherit`; `label`, `empty`), `ToParPill`, `Meter`, `TeeSwatch`.
- **Lists and controls:** `Collection` (a list with its loading and empty states), `Button` (`default`, `outline`, `secondary`, `ghost`, `destructive`, `link`, `linkMuted`; sizes up to `lg`, `toolbar` for a page's 44px bar, `inline` for a link in a line of text; `shape="pill"`), `SwatchChips` (pill chips that each carry a colour, ringed in ink when pressed so the colour reads; one or `multiple`), with `TeePicker` (the tee a round was played from, or the tee a course's card reads) and `LinePicker` (a chart's lines on and off: the score trend's score and the kinds it counts) on it, `Slider` (one number along a track, its value in words beside it), `ToggleGroup` (`segmented`, a track for a view switched in a card; `boxed`, a rounded-rectangle track with square-cornered options, for a form's choice or a page's mode; `chips`, separate pills a gap apart, the picked one filled green; `TeePicker` shares the chip but rings its pick so the swatch reads), `PickerMenu` (one of a few options: a sort, a course, a goal; a menu from `md`, a sheet on a phone; `fill` to share a phone's row), `TabBar` (a page's sections: labels over a rule, the current one underlined; scrolls on a phone, keeping it in view; not for filters), `SearchField`, `Input` and `InputGroup` (44px under a `FieldLabel`; `inline`, 40px, for a field in a row of its own or beside a button, the height of a default `Button`; one focus and invalid ring, `fieldRing`), `Field` (a 13px label in ink, help and an error with its icon under the field), `CheckChip` (a box you tick in a bordered chip), `CardFactsForm` (what's on a scorecard: the golfer's name, scores as strokes or to par, putts and shots to green, and with more than scores `CardRowOrder`, the rows dragged into the card's order with Name beside its row; the scan page and the landing page's try-it both use it, and `cardContext()` in `domain/scan.ts` words it for the scan).
- **Golf:** `RoundPreview` (`summary` is a round on its own: course, day and tee, score and pill, two nines of pills), `CoursePreview`, `ScorecardCard` (the green bar, then all 18 across from `md` or two nines on a phone), `ScorecardGrid` (the one scorecard grid: Hole row, Out/In/Tot, rows passed in), `RoundScorecard` / `ScorecardTable` (a round's rows on them), and the charts in `brand/charts/` (a course's hole by hole is `HoleProfileChart`, average to par with its spread and the score mix, by hole or hardest first; its greens and putts is `HoleGreensPuttsChart`; both measure their card with `useChartWidth`, as `RoundFlowChart` does). A whole split into shares is `ShareBar` with its `ShareLegend` (putts a hole); a score mix is `ScoreMixBar` on it (`fold` takes triples and worse as one, `size`, `legend` figures or none) with `ScoreMixLegend` under a stack of them, its segments built once in `scoreMixEntries`; a row of plain columns with a few marked is `ColumnBars`; rounds against a goal are `ScoreGoalChart`; a figure each round is `TrendAreaChart` (a line over a fill, or `mark: "dots"` under its average's line; `counts` adds holes of a kind each round in a panel of their own under it, each a line in its score colour (`scoreMarkFill()`), never a second axis on one plot; `showSeries={false}` leaves the counts alone; `windowed` adds a slider for how many of the latest rounds show). Chart ticks and labels are body-sized in `chart.axis` (the secondary ink), a round's own dots in the same. Every chart's hover card is `ChartTooltip`; a chart drawn in columns finds the hovered one with `useColumnHover` and marks its axis with `holeAxis` (`HoleNumber`, `NineDivider`, `HoleColumn`); marks that move take `useLayoutTransition`, which holds still for reduced motion. A course's card is `ScorecardCard` + `ScorecardGrid` with its own rows, never a second table.

### Motion
All animation is `framer-motion`, with its numbers from `tokens.motion` in `@/brand/theme`: `hoverScale` / `tapScale` on `spring` for hover and press, `entrance` for content arriving, `layout` for a block resizing, `draw` for a chart line, `duration.collapse`. Fast enough to feel snappy, slow enough to register; no raw `stiffness` or `duration` in a component.

### Charts
Golf-native visualizations over generic chart types where possible. Every chart is SVG drawn by hand, with D3 scales (`d3-scale`, `d3-shape`) for the maths; most draw at their box's width (`useChartWidth`) so labels keep their size. SVG paint takes `tokens.color.*` (`stroke={tokens.color.chart.muted}`), and axis ticks `chartTickStyle`. Geometry is `tokens.chart`. A chart drawn in columns finds the hovered one with `useColumnHover`; one drawn as points picks with `usePointPick` (the nearest under a mouse, a tap on a phone, a second tap puts it down).

### Brand tokens (`src/brand/`)

**`src/brand/theme/tokens.ts` holds every design value.** `tokens.gen.css` is generated from it; never edit it by hand.

- **Colours, in two layers.** `palette` holds the raw colours by hue and step (`forest[700]`, `gray[400]`, `white`); nothing else writes a colour value. `modes.light` and `modes.dark` map each semantic colour (`card`, `mutedForeground`, `score.birdie.base`) onto a palette colour, another key (`alias("foreground")`), a `mix()` or an `alpha()`. Dark is the light mapping with overrides.
- **Generated CSS.** Run `npm run gen:tokens` after changing `tokens.ts`; CI's `check:tokens` fails if the CSS is stale. A colour's CSS name is its path in kebab case (`score.birdie.onBase` is `--score-birdie-on-base` and `text-score-birdie-on-base`); a measure is `--brand-<group>-<key>` with its utility (`h-chart`, `rounded-surface`).
- **TypeScript reads `tokens.*`.** `tokens.color` is the semantic colours as `var()` references (`tokens.color.score[kind].base` is `"var(--score-<kind>-base)"`), so dark mode still switches in CSS. Numbers are real values: `tokens.chart`, `tokens.motion`, `tokens.space`, `tokens.type.label.size`.
- **Where each goes.** SVG paint takes `tokens.color.*` (`stroke={tokens.color.border}`, `<Cell fill={toParFill(toPar)} />`). HTML elements use Tailwind classes (`bg-card`, `text-score-birdie`), with a lookup of full class strings when the colour is picked at runtime (`scoreFillClass()`, `toParTextClass()`), never a class built from a template. A `var()` string isn't a colour to canvas; resolve it with `getComputedStyle` there.
- **Type roles.** `tokens.type` names each text style and bundles its size with the weight, tracking and line height that go with it: `text-caption`, `text-meta`, `text-label`, `text-body-sm`, `text-body`, `text-title`, `text-hero`, `text-eyebrow`. A class beside a role (`font-semibold`) still wins; uppercase stays a class.
- `tokens.test.ts` fails on a raw colour anywhere outside `palette` (the token files aside), on a semantic colour that doesn't map onto the palette, on a px/rem/em literal in `src/brand`, and if `capacitor.config.ts` drifts from `primary` / `background`.
- `frontend/eslint/` holds the repo's own lint rules (`golf/*`, `kit/*`, `specs/*`), on for the kit (`src/brand`, apart from `brand/theme`), the app shell and every page. Each rule's message names the kit piece, token or `domain/` helper to use instead, and each plugin's `*.test.js` shows what it flags. Their homes are `brand/theme/` for words, paint, measures and motion, and `domain/` or the server for rules and figures. `eslint.config.js` also bans API types in components, view-model work in JSX (sorting, chained array steps, `!`, number formatting, reading the clock), raw `<button>`/`<input>`/`<select>` outside the kit, `vi.fn`/`vi.mock` in Vitest tests, and look checks in espresso specs. A rule lands with the fixes for what it finds: no `eslint-disable` without a reason, no exemption lists. `scripts/ci/check_frontend_conventions.py` checks that every kit component has a preview and screenshot spec, every page has a robot plus screenshot and espresso specs, every view model has a test, and every kit component is used by something other than its own preview and tests. On the backend, `scripts/ci/check_backend_conventions.py` flags exception text sent to clients, hard-coded hole counts, and rounds read around `PlayerHistory` (`get_rounds_for_user` or the player handicap entry points called anywhere else, rounds reversed or re-sorted in `api/`), and `tests/test_package_exports.py` fails on a name `analytics`, `api` or `services` re-exports that nothing imports.

### Dark Mode

Implemented via `modes.dark` in `brand/theme/tokens.ts`, generated as a `:root.dark` block that redeclares only the values that change; aliases follow them. Score, tee and scan-row colours, `--primary` and the sidebar are the same in both modes. Views take their dark look from the tokens and `dark:` variants; `useTheme()` is only for reading and setting the preference.

---

Key files:
- `src/App.tsx` — routing; wraps the app in `ScanSessionProvider` so a scan in progress outlives navigation
- `src/types/api.gen.ts` — generated from the backend's OpenAPI schema (`frontend/openapi.json`); never edit by hand. After changing an API model run `python scripts/dump_openapi.py` then `npm run gen:api`; CI fails if either is stale. `src/types/api.ts` names the generated types (`RoundDto`, `RoundSummaryDto`, …).
- `src/domain/round.ts` — the frontend `Round`: plain data mapped from the API (`Round.fromDto`; lists get the leaner `RoundSummary` from `Round.fromSummary`, which `Round` extends), plus `Round.previewEdits` / `Round.fromScan`, the only frontend golf math (live totals while editing or reviewing a scan, following the server's rules, replaced by the saved response).
- `src/lib/api.ts` — API client (`updateRound`, `cloneCourse`, `getCourses`, `searchCourses`, `getGoalReport`, `updateUser` with `scoring_goal`, etc.)
- `src/types/` holds only `api.gen.ts` and `api.ts`: every response the frontend reads is typed by a backend `response_model` and used by its `*Dto` name. Request shapes the frontend builds live in `domain/` (`AnalyticsFilters` in `domain/analyticsFilters.ts`).
- `src/domain/course.ts` / `src/domain/courseAnalytics.ts` — `CourseSummary` (list and search results) and `CourseAnalytics` (a golfer's figures at one course, with the per-hole rows the kit's hole charts take), mapped from the DTOs in the repositories. Kit components take these domain types, never DTOs.
- `src/pages/scan/` — Photo or By hand. Photo: on a computer the drop zone (with the course), then the photo beside the course and `CardFactsForm` (`CardFacts` in the session, sent as the scan's note by `cardContext`); on a phone that form first and the photo from `PhotoSourceSheet`. A failed read's banner offers another photo at its end. Read card → processing (`ScanProgress`) → review (the photo beside the course, tee and date, the scorecard with unsure scores ringed amber; Save and Start over by the title, pinned on a phone) → saved (the round's holes, View round, Share, Scan another). By hand: the course, tee and date, then a blank card. Passes the course's holes as `course_holes` on save
- `src/pages/rounds/` — the list (scope, course and named sorts; link under the row or in a phone sheet) and `round-details/` (summary, scorecard, round flow and "vs your average"; edit picks the course and tee)
- `src/pages/courses/` — the list (a row per course: its tees and the golfer's record there) and `course-details/` (Course: the scorecard off the picked tee with the golfer's average to par and greens per hole, their record (best and worst open the round) and recent rounds, or a prompt to scan one; My performance, once played: the score trend, hole by hole, greens and putts)
- `src/pages/analytics/` — the headline figures over five sections on a `TabBar`: Profile (The Lab, folded in: the goal and its last twelve scores, the shape on the radar against the next level up from the golfer's index, a handicap or a friend, each area ahead or behind in its own figures, where to find the strokes to the goal, the peak game; over the last 20 rounds, read once Profile opens), Scoring (the score trend: the score and the holes of each kind each round, every line turned on or off, `score_trend` rows carrying `score_counts`), Ball striking, Putting, Approach. `/the-lab` lands on Profile (`?tab=profile`).
- `src/brand/components/RoundScorecard.tsx` — the round's scorecard (read-only and editable) with the To Par row, on `ScorecardCard` and `ScorecardGrid`, as the course page's card is

**Confidence display:** only `strokes` fields count as actionable review items (not putts/fairway/gir). Null putts shows N/A when putts weren't recorded on the card.

**Goal Engine design:**
- `scoring_goal` is stored as the threshold value (e.g. `89` means "break 90")
- "Achieved" = any single round with score ≤ `scoring_goal` (not average-based)
- `goal_report` returns `gap` (avg - goal), `on_track` bool, `rounds_meeting_goal`, `lowest_score` (the lowest full round), `peak_gap` (peak game average - goal), and ranked `savers[]`

- The frontend caches one goal report per goal (`queryKeys.goalReport(user, goal)`), so a newly picked goal shows no figures until its own report loads rather than the last goal's
- Each saver has: `type`, `strokes_saved`, `percentage_of_gap`, `headline` (a short title: "Cut out 3-putts"), `detail` (the golfer's figure as it stands: "2.5 a round"), `data`

### `analytics/` — Player stats and visualizations

Implemented. Exposes per-player analytics via `api/routers/stats.py`.

- `analytics/achievements.py` — achievements and milestones (`notable_achievements`): records, career totals, streaks, the home course, firsts and score/putt/GIR breaks, over the last year and lifetime
- `analytics/holes.py` — per-hole figures: average and to par by hole, difficulty rank, consistency, GIR and putts by hole, score mix by hole, `course_hole_stats` and the Out/In/Tot sums
- `analytics/scoring.py` — score and net-score trends, scoring by par, yardage buckets and hole handicap, score type distribution
- `analytics/putting.py` — putts per round, three-putts, putts a hole, putts per GIR
- `analytics/greens.py` — GIR, scores on and off the green, scrambling and up-and-down
- `analytics/recent_comparisons.py` — the Matplotlib export's round comparisons (last 5, 10 and 20); the app's "vs your average" is `analytics/round_comparison.py`
- `analytics/best_rounds.py` — the best and worst round, their ranks, full rounds and a course's record
- `analytics/score_types.py` — the chart score buckets (`SCORE_TYPE_ORDER`, eagle-or-better to quad-or-worse) and `SCORE_KINDS`
- `analytics/windows.py` — five-round rolling averages and the one-year records window (`in_window`)
- `analytics/dashboard.py` — the dashboard's figures: the L5 scoring average and its change against the last 20, the last five rounds' score mix, the handicap's move this month (`handicap_change`, with its verdict), rounds this calendar year, the WHS breakdown, and each format's totals (`format_totals`: average, best, putts and greens over complete 18- or nine-hole rounds). `GET /stats/dashboard/{id}` (built in `api/dashboard_responses.py`) sends them typed with the best round, the four newest rounds (their holes carry `running_to_par`, the last round's line) and the last 20's score and handicap trends; the frontend only formats and colours them, and the dashboard never fetches the analytics payload.
- `analytics/verdicts.py` — `change_verdict()`: the one good/bad/neutral call (`ChangeVerdict`) the dashboard, analytics, round comparison and a hole's `putts_verdict` (`verdicts.putts_verdict`, against two a hole) all colour by.
- `analytics/headline.py` — the analytics page's five headline figures (scoring average, greens, putts a round, scrambling, three-putt rate): each with its move (the last five rounds' average less every round's, over the rounds that have it; null under five), the move's verdict, and its five-round line (`AnalyticsResponse.headline`). The scoring average's move is the headline's alone: the KPIs don't carry one.
- `analytics/peak.py` — Profile's peak game: the best three complete 18-hole rounds (two at least, ranked by gross score with `best_round_ranks`), their average, and birdies/bogeys/doubles a round against every round with the strokes each difference is worth (`AnalyticsResponse.peak_game`); `peak_gap` and `peak_meets_goal` against a goal for the goal report.
- `analytics/goals.py` — `goal_report(rounds, scoring_goal, home_course_rounds)` — computes gap to goal, rounds meeting it, each scored round marked met or not, the peak game's gap to it, and ranks highest-ROI improvement areas ("savers"): three-putt bleed, blowup holes, achilles heel yardage zone, home course demon hole, GIR opportunity, scrambling opportunity, par 5 opportunity
- `analytics/benchmarks.py` — the benchmarks Profile and Scoring compare with: one table of amateur shapes by goal (and the handicap each stands for) in golf units (GIR%, scrambling%, putts per GIR, par 3/4/5 average to par); the next level up from an index (`next_level_handicap`); the tour's short game; a friend's shape from their rounds; and each par type's gap and ahead/even/behind verdict against a benchmark. `GET /stats/{id}/benchmark` sends it as `BenchmarkComparisonResponse`.
- `analytics/round_comparison.py` — round detail's "vs your average": a round against its average over the earlier complete rounds of the same format (the last 5, the last 20, all), per figure (score, putts, greens, 3-putts, putts per GIR, scrambling) its value, the average, the difference and a good/bad/neutral verdict. `GET /stats/compare/{user}/{round}` sends it as `RoundComparisonResponse`.
- The analytics page's Profile reads `AnalyticsResponse` at limit 20 (`kpis.three_putts_per_round`, `three_putt_rate`, `average_putts`, `peak_game`, `next_level_handicap`), the goal report and the benchmark comparison. Only the radar's 0–100 drawing scale stays in `frontend/src/domain/radar.ts`.

## Imports

```python
from models import Course, Hole, Tee, HoleScore, Round, User, UserTee
from database import DatabaseManager, DatabasePool, SyncCourseRepositoryAdapter
from llm import extract_scorecard, ExtractionStrategy, CourseRepository
from services.scan_service import resolve_course, build_hole_scores
```
