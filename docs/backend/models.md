# Models: golf data and domain rules

`models/` represents users, rounds, hole scores, courses, and tees using Pydantic. These objects describe valid golf data and calculate domain results without HTTP requests, SQL, or provider calls.

## Important files

| File | Responsibility |
|---|---|
| [base.py](../../models/base.py) | Shared validation and safe field updates. |
| [user.py](../../models/user.py) | Player profile, handicap seed, and scoring goals. |
| [round.py](../../models/round.py) | Round coverage, hole scores, resolved summaries, par, and tee context. |
| [hole_score.py](../../models/hole_score.py) | One hole's observed scores and statistics. |
| [course.py](../../models/course.py), [hole.py](../../models/hole.py) | Course layout and per-hole metadata. |
| [tee.py](../../models/tee.py), [user_tee.py](../../models/user_tee.py) | Tee yardages, rating coverage, user tee configuration, and when a scanned tee is a course's tee (`best_yardage_match`: at least 6 shared holes, 70% within 25 yards). |
| [hole_layout.py](../../models/hole_layout.py), [scoring.py](../../models/scoring.py) | Shared coverage/yardage rules and exact score classification. |

## How objects connect

A User can contain Rounds. A Round contains HoleScores and may reference a Course and selected tee. A Course contains Holes and Tees. Historical `par_played` and course-name snapshots let a round retain played context independently of later course edits or a missing course link.

## Model contracts

Models use explicit course layout, intended round holes, and played state. Unique identified holes determine completeness; an unread score is distinct from an intentionally unplayed hole. Missing optional observations stay unknown rather than becoming zero. Accepted historical par takes precedence over current course par.

Use resolved getters and validated correction methods such as `update_fields()`, `Round.update_hole_score()`, and tee yardage updates. Do not assume direct nested container mutations preserve validation or stored-summary freshness. Yardage mappings reject ordinary in-place edits.

`Round.scored_holes()` is worked out once and kept until any model or model list changes anywhere (`models.base.edit_count()`), so every figure in a request reads the same list. Field assignment, `update_fields()` and the list methods all count as changes; writing to a model's `__dict__` directly does not.

Partial stored-hole edits use `HoleScore.with_edits()`, which returns a validated replacement. Omitted fields keep their values and explicit null clears them, with two score-correction rules: supplying non-null strokes marks a previously unplayed hole played when `played` is omitted; if those strokes are below an omitted stored `shots_to_green`, that stale observation becomes unknown. Compatible observations survive. Explicitly supplied conflicting values remain invalid, and creating or assigning a hole directly still uses the strict model invariants.

These contracts are integrated with persistence, requests, scan assembly, and analytics. Coordinate any model contract change with those consumers. Hole counts come from `HOLES_PER_NINE`, `HOLES_PER_ROUND`, `FRONT_NINE` and `BACK_NINE` in [hole.py](../../models/hole.py); [check_backend_conventions.py](../../scripts/ci/check_backend_conventions.py) rejects hole-count literals.

## Changing this domain

Put intrinsic entity validation and reusable golf rules here. Keep ownership checks that require a caller/database in the API/workflow layers. Verify missing values, exact boundaries, rejected updates leaving prior state intact, and serialization with [test_models.py](../../tests/test_models.py).
