# BirdieEyeView frontend

React + TypeScript + Vite. Pages follow MVVM: a view (`<Page>.tsx`), a view
model (`use<Page>ViewModel.ts`), and a repository the view model talks to
instead of `fetch`.

```bash
npm install
npm run dev        # http://localhost:5173, proxies /api to localhost:8000
npm run build
```

## Tests

Three layers. Playwright runs the UI tests and screenshots; Vitest is for
view-model logic.

| Layer | Files | Command | What it proves |
|---|---|---|---|
| View model | `tests/use<Page>ViewModelTest.tsx` | `npm test` | Filter, sort, search, pagination, error mapping |
| UI test | `tests/<Page>.ui.spec.ts` | `npm run test:ui` | Behavior: tapping, typing, navigating, persisting |
| Screenshot | `tests/<Page>.screenshot.spec.ts` | `npm run test:screenshots` | Look: empty vs populated vs dark, panels open |

`src/pages/rounds/tests/` is the reference layout.

**No mocks.** No `vi.mock`, `vi.fn`, or a `page.route` returning canned JSON.
View-model tests inject `FakeRoundsRepository`; Playwright robots seed
`FakeBackend` through `FakeSession.install`. Fakes live in `src/testing/` and
are always named `Fake…`. This is enforced in review by
`.github/review-bots/ui-test-checker.md`.

**Robots, not locators.** Each screen has one fluent robot
(`<Page>.robot.ts`). Specs read `await rounds.tapChip("Best")` — every
`page.getBy…` belongs on the robot.

**Naming.** Never a bare `*.spec.ts`; Vitest would pick it up. Vitest matches
`*.test.*` and `*Test.*`, Playwright matches `*.ui.spec.ts` and
`*.screenshot.spec.ts`.

### Screenshot baselines

Baselines are the Linux renders of CI's Playwright image
(`mcr.microsoft.com/playwright`, the version in `package-lock.json`), so a
screenshot run on a Mac doesn't match them. CI checks looks, in three shards.

To change them on purpose, look at the failing run's diffs, then add the
`update-screenshots` label to the PR. `update-screenshots.yml` regenerates the
baselines in the same image, commits them to the branch and runs the check
again. Review the image diff like any other change.

The check itself never regenerates baselines, so it can always fail.
`scripts/ci/check_no_snapshot_updates.py` allows `--update-snapshots` in
`update-screenshots.yml` only.

## CI gates

| Check | Workflow | Gates |
|---|---|---|
| `Frontend unit tests`, `Frontend checks and build`, `Frontend UI tests` | `tests.yml` | Vitest; ESLint, tsc, production build; behavior |
| `Screenshots (n/4)` | `screenshots.yml` | Rendered output against committed baselines |
| `Frontend coverage comment` | `frontend-coverage-bot.yml` | PR comment: Vitest changed-line % plus AI screenshot/UI test counts |
| `Python and repo checks` | `tests.yml` | Includes the no-baseline-regeneration rule |

On a backend-only PR the frontend steps skip but the checks still report green,
so they stay safe to mark required. Both Playwright suites run against a
development-mode build (`npm run serve:browser-tests`). Every build serves the
app's own fonts from `src/brand/fonts/` (licence in `public/fonts/OFL.txt`), so
they need no network. Both Playwright jobs upload `playwright-report/` and
`test-results/` on failure, which is where the trace and the actual/diff images
land.

## App shell worker

In a production web build, `worker/appShell.js` becomes `/sw.js`. It keeps the
page and its hashed `/assets/` files on the device of anyone who has signed in,
so the app opens without waiting for the network. It ignores `/api`, other
origins and every other file. The phone apps, `npm run dev` and Playwright
builds never register it.

- **New release:** the first open after a deploy shows the release already on
  the device and fetches the new one in the background; the next open shows it.
  Every open checks the page with the server, so if the new files never arrived
  the next open comes from the network instead. So does a reload, and an open
  after two weeks without a check. With no connection the kept release opens.
- **Switch it off for everyone:** set `APP_SHELL_OFF=true` on the frontend
  service and let it restart (no build needed). `/sw.js` then serves
  `worker/appShellOff.js`, which deletes the kept files and unregisters the
  worker the next time each person opens the app; the open after that comes from
  the network.
- **Removing it from the code:** switch it off first and leave it off for a
  month. Without `/sw.js`, installed workers stay: they show the old release
  once, then load every open from the network.

## Last visit

`src/data/lastVisit.ts` keeps the session, dashboard, rounds and goal on the
device. `LAST_VISIT_OFF=true` on the frontend service, then a redeploy, stops
that and deletes what each device kept. A code revert would leave it there.

## Before pushing

```bash
npm test && npm run test:ui
npm run lint -- --max-warnings=0 && npm run typecheck && npm run build
```
