---
name: agent-pr
description: "The run every scheduled agent lane follows in BirdieEyeView: follow up on its own PRs, pick one unchecked box from its epic issue, make one change, and open it in the lane's PR format with evidence. Use only when a scheduled task says to run a lane (design, cleanup, speed, api, screen-spec), together with that lane's skill; never for a PR a person asks for in chat."
---

# Agent PR

**Scheduled runs only.** When a person asks for a PR in chat, even for a box in an epic, stop reading here: open an ordinary PR as `AGENTS.md` > Pull requests says, with a plain title and no `agent` or `lane:` label. The labels tell the lanes which PRs are theirs to follow up.

A lane is a scheduled task that does one kind of change per run. This skill is the run; `.claude/skills/<lane>/SKILL.md` says what the change is and what its PR must show. Read both before starting. No person is watching: decide, record the decision in the PR, and keep going. The exceptions are the stops listed under Unattended Runs in `.codex/skills/make-code-change/SKILL.md`.

Vendored skills this builds on, in `.claude/vendor/`: `cursor-team-kit/skills/get-pr-comments`, `loop-on-ci` and `make-pr-easy-to-review`, and `pstack/skills/principle-sequence-verifiable-units` and `principle-prove-it-works`.

## Setup

**Prove you can deliver before you read code.** After attaching the repo, run `gh api repos/TuckerBrewer12/BirdieEyeView --jq .permissions.push` and `git push --dry-run origin HEAD:refs/heads/agent/access-check`. If either is refused (403, not authorized) and attaching again doesn't fix it, the run is over: change no files, and report in one or two lines which access is missing and where Tucker grants it. A change nobody can receive is wasted, however small.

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

- Fix failing checks with new commits on that PR's branch. A check that also fails on `main` is inherited: say so in a comment, leave it, and count it as passing.
- Answer every review comment from a person or a bot. Fix what is right and reply with what changed; otherwise reply with why not. Resolve threads you've handled.
- Comments from the nightly factory dashboard are ordinary PR comments from TuckerBrewer12 or GuoAnWang25. A comment containing `<!-- factory:verdict=changes -->` is a change request: do it first. A closed PR labelled `factory:rejected` has its reason in the last factory comment: don't propose that idea again. Never add or remove `factory:*` labels.
- Bot fix PRs (`bot-fix/…`) follow the Pull requests rules in `AGENTS.md`.
- Go through the boxes in its epic claimed by the lane's PRs (a claimed box ends with ` — #<pr>`, or ` — #<pr>, #<pr>` for a stack). Re-read the epic body right before each edit, since another lane may have changed it.
  - When the claim's last PR has merged, tick the box (`- [x]`).
  - When its PRs were all closed without merging and none is labelled `factory:rejected`, drop the suffix so a later run can claim the box.
  - When the box ends with ` — in progress (<lane>, <date>)` from an earlier date and no PR came of it, drop the suffix.

## 2. Pick one box

Find the lane's epic: `gh api "$R/issues?labels=epic,lane:<lane>&state=open"`. Read its body: an overview, `- [ ]` boxes and a **Goal**.

- Take the first unchecked box that nobody has claimed (a claimed box ends with ` — #<pr>`, ` — #<pr>, #<pr>`, or ` — in progress (…)`). Honour ordering notes in the issue ("phase 5 boxes need the owner's go-ahead").
- If no box fits, explore toward the **Goal**, add what you find as a new box at the end of the list, and work that. One box is one run; if you find more, add them as boxes for later runs.
- If the box needs a decision Unattended Runs says to stop on, comment the question on the epic, quoting the box, and take the next box.

Claim it at once: edit the epic so the box ends with ` — in progress (<lane>, <YYYY-MM-DD>)`, re-reading the body right before the edit. Open no issues for a run: the epic's boxes are the only issues the lanes keep.

A box whose result is not code (a measurement, a survey) needs no PR: post the result as a comment on the epic and tick the box with ` — <comment link>`.

## 3. Branch

`agent/<lane>/<short-slug>`, from a freshly fetched `origin/main`. Stack on your own earlier PR only when this box continues it, and then follow Stacks below.

## 4. Make one change

Follow the lane skill. Backend changes go through `make-code-change` in its Unattended Runs mode. Keep the PR under 500 changed lines (generated files and PNGs don't count). If the box can't fit, split it into a stack, each PR ending in a state that passes CI on its own.

Commit with the repository's attribution: every commit ends with `Co-Authored-By: Tucker Brewer <143296271+TuckerBrewer12@users.noreply.github.com>`.

## 5. Open the PR

Title `[<lane>] <what changed, in plain words>`. Open it as a draft against `main` (or the PR below it), then add the labels `agent` and `lane:<lane>`. The body keeps the template's What? and Why? and its size box, and adds the sections after Why?:

```markdown
## What?

Part of #<epic>

<one sentence: what moved, was renamed, added or fixed>

- <only what the diff can't show; leave out when there is nothing>

## Why?

<the problem, in one or two sentences>

## Review first

- <file:area> — <why a human should look here>
- Decision (unattended): <a choice Tucker might reverse> over <alternative>, because <reason>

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

Never write `Closes #<epic>`: the epic stays open until its Goal is met. Leave out Stack when the PR isn't stacked, and the details block when there's no recon. Under Review first, at most three lines, only for things a reviewer should look at or might reverse.

**Length.** The whole body stays under 200 words, and under 100 when the change is under 50 lines; tables of numbers count. No list of files, functions or renames: the diff has them. Put the evidence in one line or one small table. Count with `wc -w` before you post, and cut until it fits.

**Images.** Push screenshots and videos to the orphan branch `factory-artifacts` under `runs/<lane>/<YYYY-MM-DD>/shots/` and embed them by raw URL: `https://raw.githubusercontent.com/TuckerBrewer12/BirdieEyeView/factory-artifacts/runs/<lane>/<date>/shots/<file>`. Touch nothing else on that branch:

```bash
git fetch --depth=1 origin factory-artifacts && git worktree add --detach /tmp/fa origin/factory-artifacts
# copy files into /tmp/fa/runs/<lane>/<date>/, then in /tmp/fa:
git add runs/<lane>/<date> && git commit -m "run: <lane> <date>" && git push origin HEAD:factory-artifacts
```

If the push is rejected, fetch, rebase onto `origin/factory-artifacts` and retry, up to 3 times.

## 6. CI, bots, ready

- Watch the check runs on the head commit until they finish, then wait a few minutes for the review bots and read every comment. Fix and reply as in step 1. Repeat up to 3 rounds (`loop-on-ci`, `get-pr-comments`).
- When every check passes or is inherited, and every comment has an answer, mark it ready for review; review bots skip drafts, so a finished draft reaches nobody. Otherwise keep it a draft and put a **Still open** line at the top of the body saying what fails and why.
- Replace the box's ` — in progress (…)` with ` — #<pr>` as soon as the draft PR exists (` — #<pr>, #<pr>` when stacked, bottom first). A later run ticks the box once the last one merges.
- Never merge, never push to `main` or a branch you didn't create, and never disable, skip or loosen a test, lint rule, screenshot threshold or bot to get green.

## 7. Factory report

Last, even when the run opened nothing, push `runs/<lane>/<date>/run.json` to `factory-artifacts` for the nightly factory dashboard: `version: 1`, `task`, `date`, `branch`, `pr`, `title`, `summary` (1–3 plain sentences: what a golfer or developer will notice), `reviewFirst`, `stillOpen`, `next`, `session` (this session's URL), `startedAt`, `finishedAt`, `stages` (`followup`, `context`, `build`, `pr`, `fix`, each `{id, label, status, detail}`), `checks` (`{name, status, detail}`, including the lane's evidence numbers) and `screenshots` (`{name, before, after}` paths under `shots/`).

## Writing

PR bodies, replies and run.json are read by two people between other work. Plain, specific sentences; numbers with units; no filler, no praise of the change.
