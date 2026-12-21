# Feature catalog

Every feature a golfer can use, written once for the web app and the iOS app. An agent's iOS job is "make this id pass".

- **Area file** (`scan.json`): the area's flows.
- **Flow**: one thing a golfer does, like scanning a card and saving it. It lists the API `operationId`s it calls and its entries.
- **Entry**: one sentence with an id. `test` names the Playwright UI test that proves it on the web, as `Spec › describe › title`; an entry with no test has `says` instead. `web` and `ios` are each `done`, `todo` or `n/a`.
- **`no-screen.json`**: API operations no screen calls yet, with why.

`scripts/ci/check_feature_catalog.py` fails when a UI test has no entry, an entry names a test that's gone, or an API operation is in no flow and not in `no-screen.json`. Renaming a test means renaming its entry's `test`.

iOS proves an entry with a Swift test named by its id. Rule entries (Vitest) and state entries (screenshot tests) join the flows next.
