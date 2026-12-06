# Analytics: statistics, handicap, and goals

`analytics/` transforms round models into measurements and summaries. API stats endpoints use those results for Dashboard, Analytics, Career, comparisons, and improvement reports.

## Important files

| File | Responsibility |
|---|---|
| [eligibility.py](../../analytics/eligibility.py) | Which holes, rounds and observations each metric may use; par/handicap resolution; unknown-aware rates. |
| [achievements.py](../../analytics/achievements.py) | Achievements and milestones: records, career totals, streaks, the home course, firsts and score/putt/GIR breaks, over the last year and lifetime. |
| [holes.py](../../analytics/holes.py) | Per-hole figures: average and to par by hole, difficulty rank, consistency, GIR and putts by hole, score mix by hole, and the Out/In/Tot sums. |
| [scoring.py](../../analytics/scoring.py) | Score and net-score trends, scoring by par, yardage and hole handicap, and score-type distributions. |
| [putting.py](../../analytics/putting.py) | Putts per round, three-putts, putts a hole, and putts per green in regulation. |
| [greens.py](../../analytics/greens.py) | Greens in regulation, scores on and off the green, scrambling and up-and-down. |
| [best_rounds.py](../../analytics/best_rounds.py) | The best and worst round (complete 18-hole rounds by gross score), the ranks of complete rounds of one format (18 by default; the round list also ranks nines among nines), full rounds, and a course's record. |
| [score_types.py](../../analytics/score_types.py) | The chart score buckets (eagle-or-better to quad-or-worse) and their order. |
| [player_history.py](../../analytics/player_history.py) | A golfer's rounds in one order (by date, same-day in save order, undated last), the windows the stats endpoints read, the handicap index and each round's trend row. |
| [windows.py](../../analytics/windows.py) | Five-round rolling averages and the one-year records window. |
| [verdicts.py](../../analytics/verdicts.py) | The one good/bad/neutral call, and a hole's putts against two. |
| [handicap.py](../../analytics/handicap.py) | WHS-based index estimate: differentials, rating coverage, course handicap, trend and used rounds. |
| [goals.py](../../analytics/goals.py) | Gap to the 18- and nine-hole scoring goals and ranked improvement estimates (one function per saver). |
| [dashboard.py](../../analytics/dashboard.py) | The dashboard's figures: the last five rounds' scoring average and its change against the last 20, their score mix, the handicap's move this month and its verdict, rounds this calendar year, the WHS breakdown, and the averages and best round by format (complete 18-hole rounds, nine-hole alongside). |
| [headline.py](../../analytics/headline.py) | The analytics page's five headline figures (scoring average, greens, putts a round, scrambling, three-putt rate); the scoring average, putts a round and three-putt rate come from rounds without nines. Each uses only the rounds where that figure was recorded: its move is the average of the last five recorded values less the average of all of them (null with fewer than five, so seven rounds with four putt counts have no putts move), with the move's verdict and a five-value rolling line over the recorded values. |
| [peak.py](../../analytics/peak.py) | Profile's peak game: the best three complete 18-hole rounds (two at least), their average, and birdies, bogeys and doubles a round against every round with the strokes each difference is worth; the goal report's peak gap. |
| [benchmarks.py](../../analytics/benchmarks.py) | Amateur shapes by goal (and the handicap each stands for) in golf units, the next level up from an index, the tour's short game, a friend's shape from their rounds, and each par type's gap and ahead/even/behind verdict. |
| [round_comparison.py](../../analytics/round_comparison.py) | Round detail's "vs your average": a round against the earlier complete rounds of the same format (the last 5, the last 20, all), per figure (score, putts, greens, three-putts, putts per GIR, scrambling) its value, the average, the difference and a verdict. |

## How results reach the app

`api/routers/stats.py` checks access, loads the golfer's [PlayerHistory](../../analytics/player_history.py) once and passes it, or a window of it, to a response builder. `PlayerHistory` is the one place rounds are ordered and windowed (limit, course, the home course, `ytd`/`1y`, and leaving nine-hole rounds out before the limit is applied), and the one place the handicap index and each round's trend row come from, so no caller reverses, re-sorts or re-aligns rounds; `scripts/ci/check_backend_conventions.py` fails a PR that loads rounds or calls the player handicap entry points anywhere else. Frontend view-model hooks shape that data for charts.

## Metric contracts

[eligibility.py](../../analytics/eligibility.py) is the one place these rules live; metrics call it rather than re-deriving them.

- **Which holes count:** a scored hole is numbered, uniquely identified, has strokes and wasn't marked unplayed (the same set `Round` totals use). Par is the par played first, then the linked course hole, so metrics don't need a linked course.
- **Which rounds count:** round results (averages, best and lowest rounds, records, score/putt/GIR breaks, goal status, handicap) use complete rounds only (`Round.is_complete()`). Hole-level metrics (GIR, putts, scrambling, scoring by par/yardage/handicap, distributions, per-hole averages) use every scored hole.
- **Nine-hole rounds:** integrated, never doubled. Hole-level and percentage figures combine nine- and 18-hole rounds (greens, scrambling, scoring by par and yardage, putts per hole, score mix, the player shape and benchmarks). Round-total figures leave nine-hole rounds out: the score, net-score, putts and three-putt trends, scoring by hole handicap, the peak game, the headline's scoring average, putts a round and three-putt rate, and the goal report's 18-hole part and savers. The analytics route and the goal report take those from a second window that drops nines before the round limit (`PlayerHistory.window(exclude_nines=True)`), so a new nine never pushes an 18 out of a "last N" window. The course page's score trend takes its complete 18-hole rounds, or, on a course with none, its rounds without nines. The handicap trend keeps every round, so the frontend pairs it with score rows by `round_id`, never by position. Nine-hole KPI fields sit alongside, unshown. Score trends keep a row per round with a `holes` format and a total only when complete.
- **Unknown is not zero:** a rate with no opportunities is `None` with its counts; unknown GIR is neither a hit nor a miss; unrecorded putts are excluded, not zero.
- **Definitions:** scrambling is par or better after a missed green; up-and-down is a missed green, at most one putt and par or better; overall percentages are total successes ÷ total opportunities; achievements use exact score names ([scoring.py](../../models/scoring.py)) while charts keep grouped buckets (Eagle+, Quad+); hole consistency is ranked only with at least three scores; a selected tee that isn't on the course has unknown yardage.
- **Time and history:** rounds are taken in date order (undated last, mixed timezone awareness handled); the one-year achievement window keeps the time of day and excludes future rounds. Lifetime achievements, milestones and round comparisons use the full history; recent windows keep their limits.

### Handicap

[handicap.py](../../analytics/handicap.py) is a WHS-based **estimate**, not an official index. It uses complete 18-hole rounds with the Course/Slope Rating covering the holes played; a rating saved without coverage covers the course's whole layout, and new saves record that coverage. Differentials are rounded to the tenth with .5 up, and the same values drive selection, the index and the used-round flags (computed from the full calculation, then shown for the displayed rounds). When there is no tee rating, a differential falls back to total minus par. The entry points are `player_handicap_index`, `player_index_window` and `player_handicap_trend` in [handicap.py](../../analytics/handicap.py); [player_history.py](../../analytics/player_history.py) calls them once over the full history with the user's seed/reset (`PlayerHistory.handicap_index`, `index_window`, `handicap_rows`). The index selects the best of the latest 20 eligible differentials, and the trend reports the index after each round with its `differential_status`.

A complete nine-hole round can have a course handicap and net score from half the index and a rating explicitly covering those nine holes. Nine-hole rounds do not yet contribute to the index: that needs the WHS expected-score method. Adjusted gross score, playing conditions and caps are also not implemented.

Best/worst rounds and their ranks use gross scores from complete 18-hole rounds only. Nine-hole and incomplete rounds have no rank, and best/worst is `None` without a complete 18-hole round.

### Goals

[goals.py](../../analytics/goals.py) judges the 18-hole goal on complete 18-hole rounds (the last N of them, with nines dropped before the limit; the home-course saver also ignores nines) and adds a `nine_hole` summary from the last N rounds of any format when a nine-hole goal is set. Savers are estimates under named, uncalibrated assumptions; they overlap and are not independent shares of the gap.

### Tests

Meaningful tests use real round/hole models and include missing observations, zero values, sparse history, mixed round formats, and exact boundaries: `test_analytics_eligibility.py`, `test_analytics_metrics.py`, `test_analytics.py`, `test_handicap.py`, `test_handicap_contracts.py`, `test_goals.py`, `test_stats_contracts.py`.
