---
name: implementation-loop
description: Project-specific backend implementation, test iteration, and completion review skill for the Golf ScoreCard app. Use only after the user approves an implementation plan, to edit code, validate behavior, review for missed gaps, and finish without committing.
---

# Implementation Loop

## Purpose

Implement the approved plan, add or update tests, run validation, and iterate until the requested change works cleanly. Use this only after explicit user approval of the branch-named implementation plan.

## Inputs

Read both branch-named artifacts:

```text
.codex/change-artifacts/recon/<branch-slug>.md
.codex/change-artifacts/implementation/<branch-slug>.md
```

Confirm the recon artifact contains `## Recon` and the implementation artifact contains `## Implementation Plan`. If approval is ambiguous or missing from the conversation, stop and ask for confirmation. In an unattended run, the plan stands without approval and amendments are recorded as `Decision (unattended)` entries; see Unattended Runs in `.codex/skills/make-code-change/SKILL.md`.

Treat the recon artifact as read-only. Treat the implementation artifact as read-only except for appending approved entries to its `### Plan Amendments` section (see below).

## Implementation Loop

Before the first edit, run the unit suite and the integration tests for the affected domain, and record any failure that already exists so it is not attributed to the change. For a change in `$parser-eval`'s scope, also take its baseline (its steps 1 to 3) now.

Repeat until the change meets the user's request and the acceptance criteria:

1. Select the next smallest coherent edit from the plan.
2. Read the target files and nearby tests before editing.
3. Edit with the repository's existing style and architecture.
4. Add the tests the plan names, E2E first per the Testing Priority in `.codex/skills/make-code-change/SKILL.md`. Add a unit test only with the plan's stated necessity reason, and update existing unit tests the change breaks.
5. Run the most focused relevant test/check.
6. If it fails, diagnose from the failure, make the smallest reasonable fix, and rerun.
7. Broaden validation when the changed surface is shared or cross-layer.
8. Keep the user updated with concise implementation progress and test results.

Once the planned edits and validation are complete, run the Completion Review Loop below before declaring the implementation finished. Passing tests alone does not complete the change.

When the plan splits the change into commits, implement them in the plan's order and save the first commit's changes as a patch before starting the next commit's edits: `git diff -- <commit 1 paths> > <scratch>/commit1.patch`, naming paths so no binary file such as `.DS_Store` is in it. `$ship-pr` stages it with `git apply --cached`.

Do not commit. Do not revert unrelated dirty work.

## Final Gates

Run these once the planned edits are done, and again after the last fix from the Completion Review Loop. Commands come from `docs/practices/testing.md`:

- the full unit suite and the full PostgreSQL integration suite
- lint, the OpenAPI check and the `scripts/ci/check_*.py` convention checks
- when the OpenAPI schema changed: follow `$api-contract-change` (regenerate both generated files, update the frontend uses it lists, and run its frontend checks)
- `git status --short` shows only the planned files: no probe, scratch or generated leftovers
- `git diff --check` is clean (scripted edits leave trailing spaces and extra blank lines)
- when the change deletes or moves code, no import it orphaned in a touched test file: `pyproject.toml` ignores F401 under `tests/**`, so compare `ruff check --isolated --select F401` on those files against the base branch

When the change is in `$parser-eval`'s scope (its When It Applies), run its steps 3 to 7: the change is not done while any eval card got worse. Each paid run needs the user's go-ahead when it is due; plan approval is not one.

## When The Plan Is Wrong

Stop before departing from the approved plan when you find that the change needs any of:

- files or domains the plan did not name
- different behavior, API/request/response contracts, persistence, or migrations
- a different testing layer or weaker coverage than the Test Plan
- changed acceptance criteria or out-of-scope items

When that happens:

1. Stop editing in the affected area. Work that does not depend on the change may continue.
2. Tell the user what you found, the evidence, and the proposed amendment, with its consequence.
3. Wait for explicit approval, as for the original plan.
4. After approval, append a dated entry to `### Plan Amendments` in the implementation artifact: what changed, why, and that the user approved it. Then continue.

Small mechanical deviations inside the planned surface, such as an extra import, a private helper in a planned file, or a renamed test, do not need approval. List them in the final response.

## Completion Review Loop

Review the implementation as a reviewer looking for omissions, rather than assuming that completing the plan proves correctness. This is the "review your own work" pass: do it before reporting the work as done, so the user never has to ask for it.

1. Read the full task diff against the base branch file by file (`git diff <base>` plus new and deleted files, generated files included), not a summary, a name sweep or passing gates. Compare it with the user's original request, every approved acceptance criterion, and any approved plan amendments. Check for missing behavior and unintended changes.
2. Read the affected surrounding code and trace changed behavior through relevant callers and layer boundaries. Look for regressions, inconsistent contracts, and relevant boundary or failure cases that the existing tests could miss.
3. For every deletion or move, find what it left orphaned: imports (`pyproject.toml` ignores F401 under `tests/**`, so compare `ruff check --isolated --select F401` on the touched test files against the base branch), helpers or constants only the removed code used, configuration and environment settings, docs and file lists. Use `$trace-impact` to find every user of the moved or deleted code, including aliased imports, re-exports and `data/`/`scripts/` callers.
4. For every doc or comment line you edited, check the whole sentence against the code, not only the part you changed: an edit can leave a stale claim standing beside it.
5. Investigate suspected gaps with code evidence and focused checks at the appropriate testing layer. Add or update regression tests when they protect meaningful behavior, at the E2E layer unless the Testing Priority's unit-test reasons apply; do not add tests merely to mirror the implementation or raise coverage. Re-check that every unit test added in this change still meets a necessity reason, and remove any that an E2E test now covers.
6. Fix confirmed findings within the approved scope, rerun the affected checks, and repeat this review against the revised implementation. Broaden validation when the finding shows a wider impact; do not rerun unrelated checks without a reason.
7. Finish only when the review finds no remaining actionable gaps within the approved scope and the Completion Standard is met. If a finding needs a plan amendment, follow When The Plan Is Wrong before editing that area. If a finding cannot be resolved or verified, report it explicitly and do not describe that area as complete or verified.

This review checks the delivered change. The separate Continuous Skill Improvement step checks the workflow itself and does not replace this review.

## Completion Standard

The loop is complete when:

- The implementation satisfies the user's original request and the approved acceptance criteria, including any approved amendments.
- The code is clean, local to the planned surface, and consistent with existing patterns.
- The planned E2E and integration tests are in place, and every new unit test has a stated necessity reason.
- The Final Gates pass, or any inability to run one is clearly explained. A failure that existed before the change is reported as such, not hidden.
- The Completion Review Loop has been performed after the last implementation fix, with no remaining actionable gaps within the approved scope; unresolved findings and verification limits are explicitly reported.
- The final response records what changed and what validation was run.

## Project-Specific Guidance

Follow the layer responsibilities in `docs/practices/backend.md`. In particular:

- Keep domain validation in `models/` and request/response shape in `api/request_models.py` and `api/schemas.py`.
- Keep business logic in `services/` when it would otherwise crowd routers.
- Keep async database behavior in repositories and row/model conversion in `database/converters.py`.
- Normalize scan-derived values with `services/scan_normalization.py` before constructing strict Pydantic models; reject values that would need guessing instead of clamping or rewriting them.

Take test and lint commands from `docs/practices/testing.md`; do not copy them from memory or older notes. Mock provider APIs and other true external boundaries. For database work, use fakes only for Python-side branching, conversion, or error translation; validate SQL, constraints, transactions, ownership filters, PostgreSQL types/extensions, and persistence round trips with the disposable PostgreSQL integration suite.

## Final Response

Finish with:

- changed files
- tests added by layer (E2E, integration, unit with its necessity reason) and the checks run with their results
- completion review outcome, including gaps fixed and anything unresolved or unverified
- plan amendments and small deviations, if any
- `docs/` guides and `AGENTS.md` rules the change made inaccurate
- what the frontend owner needs to know, if anything
- recon and implementation artifact paths
- residual risks or review notes

Keep it concise and do not ask whether to commit.

## Continuous Skill Improvement

At the end of every invocation, check whether this implementation run exposed a reusable gap in this skill. Typical evidence:

- The plan needed an amendment that the rules above did not cover, or the amendment process caused friction.
- Validation guidance pointed to the wrong command, layer, or source.
- A recurring failure pattern took several iterations that a short rule would have avoided.

When the evidence is concrete, follow the rules under Continuous Skill Improvement in `.codex/skills/make-code-change/SKILL.md`: the smallest correction, kept separate from the user's task and listed under "Skill changes", with no weakened gates. If no reusable gap appeared, leave the skill unchanged.
