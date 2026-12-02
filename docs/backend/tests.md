# Backend tests: behavior and integration

The root `tests/` directory covers Models, Analytics, services, API routes/security, and persistence. [pyproject.toml](../../pyproject.toml) holds pytest, coverage, and Ruff configuration.

## Main test boundaries

| Area | Typical files | What to verify |
|---|---|---|
| Models | `test_models.py` | Validation, safe updates, coverage, and resolved calculations. |
| Analytics | `test_analytics.py`, `test_handicap.py`, `test_handicap_properties.py`, `test_goals.py` | Real observation denominators, history/format eligibility, and numerical results. `test_handicap_properties.py` uses Hypothesis to check the WHS rules over generated indexes, ratings and rounds; CI (`CI` set) runs a derandomized profile from `tests/conftest.py` so a failure reproduces on re-run. |
| API | `test_*_routes.py`, security/dependency tests, [`integration/test_api_e2e.py`](../../tests/integration/test_api_e2e.py) | Authentication, ownership, status/schema contracts, and failure handling. The end-to-end file drives the real app over HTTP on PostgreSQL, replacing only email, the OCR/merge providers and (for reports) the storage backend, and covers the auth lifecycle (including resend and the emailed link), cross-user ownership and visibility, the scan upload-to-save flow, the committed Mistral captures graded against the large eval answer keys (`fixtures/mistral/`, merge skipped, per-case minimums), the scan error-message choice, upload rejection, anonymous failed-scan reports, rate limits, and stats on seeded rounds. |
| Payload budgets | [`integration/test_payload_budgets.py`](../../tests/integration/test_payload_budgets.py) | Every GET route's JSON body against its byte budget on the Scheffler data (224 rounds), and that no GET route is left without one. Budgets are the measured size plus 10%, rounded up to the next kB. |
| Services/parser | `test_scan_service.py`, OCR/parser/merger tests | Orchestration, stable fixtures, retries, and malformed/missing data. |
| Reports | `test_scan_report_*.py` | Anonymous contract, sanitization, encryption, storage, and retrieval. |
| Database | `test_database*.py`, `integration/` | SQL mapping/unit behavior and real PostgreSQL constraints/transactions. |

Fake providers and repositories keep unit tests deterministic. A response test that mocks all aggregation inputs does not validate the underlying math; pair boundary tests with real-model calculation cases when changing calculations.

Run focused tests for the changed behavior, then required broader checks. Integration tests require an explicit `TEST_DATABASE_URL` and reset schemas. Live scan evaluation and report-provider smoke checks are separate opt-in operations. See [testing practices](../practices/testing.md) for commands and limits.
