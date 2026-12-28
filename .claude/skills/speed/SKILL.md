---
name: speed
description: "Speed lane for BirdieEyeView: find and ship one measured speedup per run, with timings before and after in the PR. Use with agent-pr when a scheduled task runs the speed lane, or when asked to make a page or endpoint faster and prove it."
---

# Speed lane

One measured speedup per run. In a scheduled run, follow `.claude/skills/agent-pr/SKILL.md` for the run; this skill is the change and its evidence. When a person asks in chat, use only what this skill says about making the change, then open an ordinary PR as `AGENTS.md` > Pull requests says.

Apply, from `.claude/vendor/pstack/skills/`: `benchmark-checklist` (every number in the PR passes it), `principle-explain-the-number` and `principle-prove-it-works`.

## Picking

- Epic: the issue labelled `epic` and `lane:speed`. Its boxes come first. With none left, measure before choosing: entry and route chunk sizes (`npm run build && npm run size`), slow endpoints on realistic data, serial awaits, N+1 queries, payload sizes, asset weight. Add what you find as a box and work it.
- Pick the change with the biggest effect on something a golfer waits for that fits one PR. A gain smaller than run-to-run noise is not a speedup; say so and pick another.
- Scan pipeline latency only when quality provably holds; that needs the live eval, which costs credits, so it is a stop under Unattended Runs.

## Measuring

Use `docs/practices/performance.md` and `scripts/perf/` when they are on `main`. Until then, measure the way the 11-24 speed stack (#746–#752) did:

- Frontend: production builds served by `frontend/server.js` behind a local TLS proxy, since Chrome sends brotli only over HTTPS. Don't use Playwright `page.route` (it disables the HTTP cache), and don't time with `waitFor` (it polls every 500 ms past about 0.8 s); mark milestones with an in-page `requestAnimationFrame` probe. Throttle as a slow phone and as 4G.
- Backend: a real uvicorn on Postgres 16 with the Scheffler rounds loaded 4× (dates shifted back 0–3 years, 224 rounds), and a small TCP proxy in front of Postgres adding round-trip delay. Report the DB round trip you used.
- Each side at least 5 runs, alternating base and change. Report the median and the range.

## Evidence (required in the PR)

```markdown
| Measurement | Before | After | Runs |
|---|---|---|---|
| Analytics page, slow phone (median) | 2,940 ms | 2,480 ms | 7 each, range ±60 ms |
```

Under the table: the conditions (device throttling, network, DB round trip, data), the limiter you found, and the command that reproduces it. One primary number leads the PR summary. If a measurement got worse anywhere, list it too.

Add the numbers to run.json `checks` as `{"name": "<measurement>", "status": "pass", "detail": "<before> → <after>"}`.
