---
status: proposed
---

# API v1 conventions

The API has 41 routes across 7 routers and no shared rules: the caller's identity comes from the path on 14 routes (`/stats/dashboard/{user_id}`, `/users/{user_id}/tees`) and from the session on others (`/users/me/friends`); three partial edits use `PUT` and two use `PATCH`; lists return bare arrays; and only four error messages carry a machine-readable `code`. `/api/v1` will be the contract old app builds and a `swift-openapi-generator` client depend on, so each router moves onto these six rules when it moves to `/api/v1`. Each section lists the options considered and the recommendation; a reviewer accepting this ADR accepts the recommendations unless a section says otherwise.

## 1. The caller is `/me`

Today 14 routes take `{user_id}` in the path, and 13 of them return 403 unless it is the caller (`get_self`, or the same check inline). Only one route reads another golfer's data: analytics, which accepted friends may view.

- **A. `/me` for the caller's own data; `/users/{user_id}` only where another golfer's data is readable.** (recommended)
- B. Keep `{user_id}` in every path. Every call needs the id before it can be made, and every route carries a 403 branch that only fires on a client bug.
- C. Flat session-scoped paths (`/rounds`, `/dashboard`). Shorter, but `/courses` would then mean both "all courses" and "my courses".

With A, everything the caller owns lives under `/me`, collection and item alike (`/me/rounds/{round_id}`, `/me/tees/{tee_id}`, `/me/friends/{friendship_id}`), and ownership is still checked on every item. Shared resources keep their own root (`/courses/{course_id}`). No request parameter carries the caller's own id: `?user_id=` on `/courses` and `/courses/search` goes too.

## 2. Naming

- Paths: plural nouns, lowercase kebab-case segments, path parameters named `<resource>_id`.
- Actions that aren't create, read, update or delete are `POST` to a verb under the resource: `/me/rounds/{round_id}/link-course`, `/courses/{course_id}/clone`, `/scan/extract`.
- JSON fields stay snake_case. Switching to camelCase (the other option) would rename every field the frontend and the Pydantic models use, and the Swift generator maps names itself.
- A resource's own id is `id`; a reference is `<thing>_id`. `AuthUserResponse.user_id` is the one outlier and becomes `id`.
- Every route sets an explicit, unique `operationId` equal to its function name (`get_round`), through FastAPI's `generate_unique_id_function`. Today's generated ids (`get_rounds_for_user_api_rounds_user__user_id__get`) become the Swift client's method names, and they change whenever a path does.

## 3. Summary and detail

Rounds and courses already have a pair: `RoundSummaryResponse` and `RoundResponse`, `CourseSummaryResponse` and `CourseResponse`.

- **A. One summary and one detail shape per resource: a list returns summaries, an item route returns the detail.** (recommended)
- B. Sparse fieldsets (`?fields=`). Every field becomes optional in the OpenAPI schema, so the Swift and TypeScript types lose what they can rely on.
- C. One shape everywhere. Lists pay for holes and tees they don't draw.

A write returns the shape its item `GET` returns, typed by a `response_model`, so the client can put the reply straight into its cache. Today `POST /courses`, `PUT /courses/{course_id}` and `POST /courses/{course_id}/clone` return `CourseSummaryResponse`, and `POST /rounds/{round_id}/link-course` returns `RoundSummaryResponse`, so each moves to the detail shape when its router moves. A summary carries no nested collections.

## 4. Pagination

Two lists are paged today, by `limit` and `offset`, and return bare arrays: rounds (default 100, at most 500) and courses (default 50, at most 100).

- A. Keep `limit`/`offset` and bare arrays. A bare array has nowhere to say whether there is another page, and adding that later changes the response type.
- **B. An envelope `{ "items": [...], "next_cursor": "<opaque>" | null }`, with `?cursor=` and `?limit=`.** (recommended)
- C. Keyset parameters in the query (`?before_date=&before_id=`). Stable under inserts, but exposes the sort key in the contract.
- D. `page`/`page_size`. The same as A with different names.

With B, the cursor can encode today's offset at first and become a keyset later without a contract change. Every list route returns the envelope, so a client has one list shape. Rounds and courses take `cursor` and `limit` from the start; the others (`/me/tees`, `/me/friends`, `/me/played-courses`, course search, which stops at 20 rows) return everything with `next_cursor: null` until one needs paging, which then needs no contract change. No `total`: no screen shows one, and it can be added later as an optional field.

## 5. Error envelope

Today an error is `{"detail": "<sentence>", "code"?: "<CODE>"}` (`ErrorResponse` in `api/schemas.py`). `code` is sent only for the four messages in `ERROR_CODES` in `api/messages.py` (`EMAIL_NOT_VERIFIED`, `NOT_AUTHENTICATED`, `INVALID_OR_EXPIRED_TOKEN`, `FORBIDDEN`). Validation errors are already one sentence (`_validation_message` in `api/main.py`, #774), and `ErrorResponse` is documented on every 422. A scan failure adds `"failure"`.

- A. Keep today's `{"detail", "code"?}` and give every message a `code`.
- **B. RFC 9457 problem details (`application/problem+json`): `status`, `title`, `detail` (the user-facing sentence, as today), a stable `code`, and `errors: [{"field", "message"}]` on validation failures.** (recommended)
- C. A custom `{"error": {"code", "message"}}`. Every client error parser changes.

B keeps `detail` a string, so the current frontend parser keeps working. `code` is the `api/messages.py` constant name in upper snake case, the format installed builds already receive (`EMAIL_NOT_VERIFIED`), and every message gets one, so the Swift client can switch on it without matching English text. `errors` names the field that failed, which today's single sentence can't. A scan failure keeps `failure` as an extension member, and 429 replies keep `Retry-After`. Every route declares the shared `Problem` schema for its 4xx and 5xx replies, so generated clients get typed errors. 5xx replies stay generic (`api/error_responses.py`).

## 6. `PATCH` for edits

`PUT /rounds/{round_id}`, `PUT /courses/{course_id}` and `PUT /users/{user_id}/tees/{tee_id}` are partial updates: an omitted field keeps its value and `null` clears it. `PATCH /users/{user_id}` and `PATCH /users/me/friends/{friendship_id}` are partial too.

- A. Keep `PUT` for partial edits. HTTP says `PUT` replaces the whole resource, so a generated client or a retrying proxy may treat it as one.
- **B. `PATCH` with JSON Merge Patch semantics (RFC 7396): omitted means unchanged, `null` means cleared, a value sets it.** (recommended)
- C. JSON Patch (RFC 6902) operation lists. Precise, but the OpenAPI schema becomes a generic operation array and the generated types lose the resource's fields.

The body is sent as `application/json`; requiring `application/merge-patch+json` would buy nothing the schema doesn't already say. One documented exception to merge-patch: a round's `hole_scores` lists only the holes to change, matched by `hole_number`, instead of replacing the array. `PUT` is kept for whole replacement, which no route does today. This rule is how the repo keeps unknown, omitted and explicitly cleared apart.

## How the moves land

Each router moves in its own PR: the `/api/v1` routes follow these rules beside the old `/api/...` routes, the frontend repositories switch to them in the same PR, and the old paths are deleted by the epic's last box. Proposed v1 paths for the routes that take an id today:

| Today | v1 |
|---|---|
| `GET /stats/dashboard/{user_id}` | `GET /me/dashboard` |
| `GET /stats/analytics/{user_id}` | `GET /me/analytics`; a friend's: `GET /users/{user_id}/analytics` |
| `GET /stats/{user_id}/goal-report`, `/benchmark`, `/played-courses` | `GET /me/goal-report`, `/me/benchmark`, `/me/played-courses` |
| `GET /stats/compare/{user_id}/{round_id}` | `GET /me/rounds/{round_id}/comparison` |
| `GET /stats/course-analytics/{user_id}/{course_id}` | `GET /me/course-analytics/{course_id}` |
| `GET /rounds/user/{user_id}` | `GET /me/rounds` (paged envelope) |
| `GET`, `PUT`, `DELETE /rounds/{round_id}` | `GET`, `PATCH`, `DELETE /me/rounds/{round_id}` |
| `POST /rounds/{round_id}/link-course` | `POST /me/rounds/{round_id}/link-course` |
| `GET`, `PATCH /users/{user_id}` | `GET`, `PATCH /me` |
| `GET`, `POST /users/{user_id}/tees` | `GET`, `POST /me/tees` |
| `PUT`, `DELETE /users/{user_id}/tees/{tee_id}` | `PATCH`, `DELETE /me/tees/{tee_id}` |
| `/users/me/friends[/{friendship_id}]` | `/me/friends[/{friendship_id}]` |
| `PUT /courses/{course_id}` | `PATCH /courses/{course_id}` |

`/auth/*`, `/scan/*` and the rest of `/courses` keep their paths under `/api/v1`; `GET /auth/me` stays the session check and `GET /me` is the profile.
