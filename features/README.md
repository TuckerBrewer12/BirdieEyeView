# Feature catalog

Every feature a golfer can use, written once for the web app and the iOS app. An agent's iOS job is "make this id pass".

- **Area file** (`scan.json`): the area's flows.
- **Flow**: one thing a golfer does, like scanning a card and saving it. It lists the API `operationId`s it calls and its entries, in three kinds:
  - `behaviour`: what the golfer does and sees. `test` names the Playwright UI test as `Spec › describe › title`; an untested one has `says` instead.
  - `rules`: logic with inputs and outputs. `test` names a Vitest `describe` block as `path/from/src.test.ts › describe`.
  - `states`: what a page draws. `test` names a page screenshot test, as for behaviour.
- **Entry**: one id per thing to prove. `web` and `ios` are each `done`, `todo` or `n/a`.
- **`domain.json` and `kit.json`**: rules every page shares, and the shared components.
- **`no-screen.json`**: API operations no screen calls yet, with why.

`scripts/ci/check_feature_catalog.py` fails when a UI test, Vitest block or page screenshot test has no entry, an entry names a test that's gone, or an API operation is in no flow and not in `no-screen.json`. Renaming a test means renaming its entry's `test`.

iOS proves an entry with a Swift test named by its id.
