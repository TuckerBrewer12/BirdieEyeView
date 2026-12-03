# How the application fits together

BirdieEyeView turns a physical golf scorecard into an editable round, stores accepted round data, and summarizes a player's history.

## Main flow

1. The React app selects or captures a scorecard and collects optional player/course context.
2. Scan hooks call FastAPI through the shared API client. OCR and parsing produce observations; the user reviews the resulting scores.
3. Saving passes the reviewed data through scan orchestration, domain models, and PostgreSQL repositories.
4. Dashboard, analytics, career, and improvement pages request summaries derived from saved rounds.
5. A failed scan can be reported explicitly. That is a separate anonymous submission to encrypted private object storage; it is not a saved round or a database scan record.

## Responsibility map

| Source area | Owns |
|---|---|
| `frontend/src/pages`, `data`, `domain`, `brand` | Page composition, interactive state, query orchestration, and presentation. |
| `api/` | HTTP contracts, authentication/authorization, request dependencies, and error translation. |
| `services/` | Scan, course-linking, user-tee and auth workflows, scan assembly, external provider adapters, and report storage. |
| `models/` | Golf entities, validation, relationships, and domain calculations. |
| `analytics/` | Statistics, handicap calculations, goal analysis, and Python chart exports. |
| `database/` | PostgreSQL pool, repositories, schema/migrations, and row/model conversion. |
| `tests/` | Backend behavioral checks and isolated database integration tests. |

Services import nothing from `api/`; routers check access, parse requests and map errors, and response builders (`api/*_responses.py`) shape replies. See [backend practices](practices/backend.md).

## Frontend entry points

`frontend/src/main.tsx` provides the React Query client. `App.tsx` installs authentication, theme and the scan session, selects public/authenticated routes, and wraps signed-in pages in `AppLayout`. The same `/` URL shows the landing page when signed out and Dashboard when signed in. The native shell uses the React app through Capacitor.

## Extraction entry points

The pipeline is Mistral OCR, an optional Gemini table merge, `mistral_scorecard_parser.py`, and assembly in `services/scan_assembly.py`; the scan router handles HTTP. See [extraction](backend/extraction.md).
