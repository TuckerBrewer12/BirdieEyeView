# Vendored skills

Open-source skills the agent lanes build on. They are copied unchanged from [cursor/plugins](https://github.com/cursor/plugins) at commit `eb55343ae3a4756eb49fee9367d1e870992414b4`, each pack with its MIT licence.

They live outside `.claude/skills/` on purpose: nothing invokes them directly. A lane skill in `.claude/skills/` names the files it applies, and the agent reads them from here.

| Pack | Skills | Licence |
|---|---|---|
| `pstack/` (Lauren Tan) | `benchmark-checklist`, `blast-radius`, `principle-experience-first`, `principle-explain-the-number`, `principle-migrate-callers-then-delete-legacy-apis`, `principle-prove-it-works`, `principle-sequence-verifiable-units`, `principle-subtract-before-you-add` | `pstack/LICENSE` |
| `cursor-team-kit/` (Cursor) | `deslop`, `get-pr-comments`, `loop-on-ci`, `make-pr-easy-to-review`, `run-smoke-tests` | `cursor-team-kit/LICENSE` |

Where a vendored skill names a Cursor tool or another skill that isn't here, use the nearest Claude Code equivalent. Where it conflicts with `AGENTS.md`, `AGENTS.md` wins.

To update: copy the same skill folders from a newer commit, change the commit above, and keep the diff to the copy alone.
