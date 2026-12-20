---
name: agent-pr
description: "The run every scheduled agent lane follows in BirdieEyeView: follow up on its own PRs, pick one unchecked box from its epic issue, make one change, and open it in the lane's PR format with evidence. Use when a scheduled task says to run a lane (design, cleanup, speed, api, screen-spec), together with that lane's skill."
---

# Agent PR

A lane is a scheduled task that does one kind of change per run. This skill is the run; `.claude/skills/<lane>/SKILL.md` says what the change is and what its PR must show. Read both before starting. No person is watching: decide, record the decision in the PR, and keep going. The exceptions are the stops listed under Unattended Runs in `.codex/skills/make-code-change/SKILL.md`.

Vendored skills this builds on, in `.claude/vendor/`: `cursor-team-kit/skills/get-pr-comments`, `loop-on-ci` and `make-pr-easy-to-review`, and `pstack/skills/principle-sequence-verifiable-units` and `principle-prove-it-works`.

## Setup

- The repo is `TuckerBrewer12/BirdieEyeView`. If it isn't in the session, attach it with `add_repo` (access `push`) and clone it.
- GitHub's GraphQL API is not available in these sessions, so `gh pr create`, `gh pr checks` and `gh pr view` fail. Use REST through `gh api`:

```bash
R=repos/TuckerBrewer12/BirdieEyeView
gh api "$R/pulls?state=open&per_page=100" --jq '.[] | select(any(.labels[]; .name == "lane:<lane>")) | "\(.number) \(.head.ref)"'
gh api "$R/commits/<sha>/check-runs?per_page=100" --jq '.check_runs[] | "\(.name) \(.status) \(.conclusion)"'
gh api "$R/issues/<n>/comments"; gh api "$R/pulls/<n>/comments"; gh api "$R/pulls/<n>/reviews"
gh api "$R/pulls" -f title='<title>' -f head='<branch>' -f base='main' -F body=@/tmp/body.md -F draft=true
gh api "$R/issues/<n>/labels" -f 'labels[]=agent' -f 'labels[]=lane:<lane>'
gh api -X POST "$R/pulls/<n>/ccr/ready_for_review"
gh api "$R/pulls/<n>/ccr/review_threads"; gh api -X POST "$R/pulls/<n>/ccr/comments/<comment_id>/resolve"
```

## 1. Follow up

Before anything new, go through the lane's own open PRs (label `lane:<lane>`):

- Fix failing checks with new commits on that PR's branch. A check that also fails on `main` is inherited: say so in a comment and leave it.
- Answer every review comment from a person or a bot. Fix what is right and reply with what changed; otherwise reply with why not. Resolve threads you've handled.
- Comments from the nightly factory dashboard are ordinary PR comments from TuckerBrewer12 or GuoAnWang25. A comment containing `<!-- factory:verdict=changes -->` is a change request: do it first. A closed PR labelled `factory:rejected` has its reason in the last factory comment: don't propose that idea again. Never add or remove `factory:*` labels.
- Bot fix PRs (`bot-fix/…`) follow the Pull requests rules in `AGENTS.md`.
- For each of the lane's run issues closed since the last run (their PR merged), tick its box in the epic (`- [x]`). Re-read the epic body right before the edit, since another lane may have changed it.
- For each of the lane's open run issues with no open PR (a run that stopped before opening one), close the run issue as not planned with a line saying why, and drop the ` — #<n>` suffix from its box in the epic. Re-read the epic body right before the edit. The box stays unchecked, so a later run can claim it.

## 2. Pick one box

Find the lane's epic: `gh api "$R/issues?labels=epic,lane:<lane>&state=open"`. Read its body: an overview, `- [ ]` boxes and a **Goal**.

- Take the first unchecked box that nobody has claimed (a claimed box ends with ` — #<n>`, its run issue). Honour ordering notes in the issue ("phase 5 boxes need the owner's go-ahead").
- If no box fits, explore toward the **Goal**, add what you find as a new box at the end of the list, and work that. One box is one run; if you find more, add them as boxes for later runs.
- If the box needs a decision Unattended Runs says to stop on, comment the question on the epic, quoting the box, and take the next box.

Then open the run issue, the link between the epic and your PR:

```bash
gh api "$R/issues" -f title='<what this run changes, in plain words>' -F body=@/tmp/run.md -f 'labels[]=agent' -f 'labels[]=lane:<lane>'
gh api "$R/issues/<epic>/sub_issues" -F sub_issue_id=<the new issue's id, not its number>
```

The body quotes the box and names the epic and lane: `One agent run for a box in #<epic>:`, the box as a `>` quote, then `Lane: \`<lane>\`.` Claim the box at once by editing the epic so the box ends with ` — #<run issue>`, re-reading the body right before the edit. One box, one run issue, even when the work becomes a stack.

## 3. Branch

`agent/<lane>/<short-slug>`, from a freshly fetched `origin/main`. Stack on your own earlier PR only when this box continues it, and then follow Stacks below.

## 4. Make one change

Follow the lane skill. Backend changes go through `make-code-change` in its Unattended Runs mode. Keep the PR under 500 changed lines (generated files and PNGs don't count). If the box can't fit, split it into a stack, each PR ending in a state that passes CI on its own.

Commit with the repository's attribution: every commit ends with `Co-Authored-By: Tucker Brewer <143296271+TuckerBrewer12@users.noreply.github.com>`.

## 5. Open the PR

Title `[<lane>] <what changed, in plain words>`. Open it as a draft against `main` (or the PR below it), then add the labels `agent` and `lane:<lane>`. The body keeps the template's What? and Why? and its size box, and adds the sections after Why?:

```markdown
## What?

Closes #<run issue>

- <what changed, by file or behaviour>

## Why?

<the problem, in a sentence or two>

## Review first

- <file:area> — <why a human should look here>
- Decision (unattended): <choice made> over <alternative>, because <reason>

## Evidence

<exactly what the lane skill requires>

## Stack

| PR | Base | Change |
|---|---|---|

<details><summary>Recon and plan</summary>

<the make-code-change recon and plan summaries, for backend changes>

</details>

- [ ] Over 500 lines on purpose
```

Only the PR that finishes the box says `Closes #<run issue>`; the PRs below it in a stack say `Part of #<run issue>`, so the issue closes when the last one merges. Leave out Stack when the PR isn't stacked, and the details block when there's no recon. List every `Decision (unattended)` under Review first.

**Images.** Push screenshots and videos to the orphan branch `factory-artifacts` under `runs/<lane>/<YYYY-MM-DD>/shots/` and embed them by raw URL: `https://raw.githubusercontent.com/TuckerBrewer12/BirdieEyeView/factory-artifacts/runs/<lane>/<date>/shots/<file>`. Touch nothing else on that branch:

```bash
git fetch --depth=1 origin factory-artifacts && git worktree add --detach /tmp/fa origin/factory-artifacts
# copy files into /tmp/fa/runs/<lane>/<date>/, then in /tmp/fa:
git add runs/<lane>/<date> && git commit -m "run: <lane> <date>" && git push origin HEAD:factory-artifacts
```

If the push is rejected, fetch, rebase onto `origin/factory-artifacts` and retry, up to 3 times.

## 6. CI, bots, ready

- Watch the check runs on the head commit until they finish, then wait a few minutes for the review bots and read every comment. Fix and reply as in step 1. Repeat up to 3 rounds (`loop-on-ci`, `get-pr-comments`).
- When checks pass and every comment has an answer, mark it ready for review. Otherwise keep it a draft and put a **Still open** line at the top of the body saying what fails and why.
- Add a line to the run issue with the PR number (`PR: #<pr>`, every PR when stacked). Merging the closing PR closes the run issue; a later run ticks the box.
- Never merge, never push to `main` or a branch you didn't create, and never disable, skip or loosen a test, lint rule, screenshot threshold or bot to get green.

## 7. Factory report

Last, even when the run opened nothing, push `runs/<lane>/<date>/run.json` to `factory-artifacts` for the nightly factory dashboard: `version: 1`, `task`, `date`, `branch`, `pr`, `title`, `summary` (1–3 plain sentences: what a golfer or developer will notice), `reviewFirst`, `stillOpen`, `next`, `session` (this session's URL), `startedAt`, `finishedAt`, `stages` (`followup`, `context`, `build`, `pr`, `fix`, each `{id, label, status, detail}`), `checks` (`{name, status, detail}`, including the lane's evidence numbers) and `screenshots` (`{name, before, after}` paths under `shots/`).

## Writing

PR bodies, replies and run.json are read by two people between other work. Plain, specific sentences; numbers with units; no filler, no praise of the change.
