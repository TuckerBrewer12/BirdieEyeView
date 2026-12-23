# PR previews

Comment `/build` on a pull request to get a link to that PR's frontend, running.

The `PR preview` workflow (`.github/workflows/pr-preview.yml`) builds `frontend/` at the PR's head commit, deploys the static build to Vercel as a preview deployment and comments the URL on the PR (a 👍 on the `/build` comment means it started). Comment `/build` again after pushing; each run is a new deployment.

- Only owners, members and collaborators can trigger it, and only for branches of this repository, not forks.
- It should take under 30 seconds once a runner picks it up. Dependencies and the Vercel CLI come from caches saved on `main` (the dependency one is shared with the `Tests` workflow); a PR that changes `package-lock.json` installs its own the first time, which takes longer.
- It only bundles the app. Type errors don't stop a preview; the `Tests` workflow reports those.
- The PR's code is built as an unprivileged user with an empty environment, so it can't read the deploy step's secrets.
- The preview serves the app on its own domain and proxies `/api/*` to `PREVIEW_API_URL`, so the browser sees one origin: no CORS change, and sign-in works with the bearer token as usual.
- Backend changes in the PR are not in the preview; it uses whichever backend `PREVIEW_API_URL` names. It points at the production backend, so a preview reads and writes real data.
- Vercel's deployment protection is on by default, so a preview opens only for people signed in to the Vercel account that owns the project.
- An `issue_comment` workflow runs from the default branch, so a change to this workflow takes effect once it is merged. A PR that edits it gets a preview from its own version on every push, to try the change out.

## Setup

1. Create a Vercel token at vercel.com/account/tokens.
2. Create an empty Vercel project for previews (in an empty folder: `npx vercel link --yes --project birdieeyeview-preview`). Its `.vercel/project.json` holds `orgId` and `projectId`. Leave it unconnected from Git so Vercel doesn't build every push itself.
3. In the repository's Settings → Secrets and variables → Actions, add the secrets `VERCEL_TOKEN`, `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID`, and `PREVIEW_API_URL` (a variable or a secret) set to `https://birdieeyeview-production.up.railway.app` (the backend's public URL, without `/api`).
