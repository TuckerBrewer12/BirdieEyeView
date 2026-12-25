---
name: design
description: "Design lane for BirdieEyeView: fix one UI cleanup box per run, with before/after screenshots at desktop and mobile, light and dark, in the PR. Use with agent-pr when a scheduled task runs the design lane, or when asked to polish a screen, component or chart."
---

# Design lane

One UI fix per run. In a scheduled run, follow `.claude/skills/agent-pr/SKILL.md` for the run; this skill is the change and its evidence. When a person asks in chat, use only what this skill says about making the change, then open an ordinary PR as `AGENTS.md` > Pull requests says.

Apply `.claude/vendor/pstack/skills/principle-experience-first` and `.claude/vendor/cursor-team-kit/skills/run-smoke-tests`.

## Picking

- Epic: the issue labelled `epic` and `lane:design`. Each box is a screenshot and a line on what's off; take the first open one. Open the screenshot and find the screen in `frontend/src/pages/`.
- With no box left, compare pages against the epic's goal and the design canvas (Claude Design canvas "BirdieEyeView Component Redesign", slug `d5d4cc3b-2aa4-4df3-a67d-185de105ae96`, read with the artifact tools if they are available; never edit it). Add what you find as a box and work it.

## Doing it

- Follow `AGENTS.md` and the frontend lint rules: build from the kit, every value a token, MVVM per page, no mocks. A generic fix goes into the kit component, with its preview and screenshot spec, so every page gets it.
- The direction already set: solid colours for buttons and banners rather than tinted treatments, polish at whole-page level, and the current banner and dialog designs stay.
- Screenshots will change on purpose. Push, let CI fail with the diffs, check that only the screens you meant changed, then add the `update-screenshots` label so CI regenerates the baselines. A screenshot you didn't mean to change means a cause to fix, not a baseline to update.

## Evidence (required in the PR)

For each screen or state changed, against the same fixtures and data: before (base commit) and after (your branch), at 1280×800 and 390×844, in light and dark. Capture them with Playwright against `FakeBackend`, the way the page's robot does. At most 8 pairs, PNGs under 1.5 MB, named `<screen>-<desktop|mobile>-<light|dark>-<before|after>.png`, pushed to `factory-artifacts` as `agent-pr` describes.

```markdown
| | Before | After |
|---|---|---|
| Dashboard, mobile, light | ![](<raw url>) | ![](<raw url>) |
```

Put the issue's screenshot first, so the reviewer sees the complaint and the fix together. When an interaction changed (a transition, a gesture, a loading state), add a short Playwright video converted to mp4 or GIF. List every regenerated baseline and why it changed. Fill run.json `screenshots` with the same pairs.
