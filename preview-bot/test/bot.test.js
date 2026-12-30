import assert from 'node:assert/strict'
import { createHmac } from 'node:crypto'
import { afterEach, beforeEach, test } from 'node:test'
import { POST } from '../api/github.js'
import { buildRequest } from '../lib/command.js'
import { deploymentFor } from '../lib/deployment.js'
import { runPreview } from '../lib/preview.js'

const REPO = 'owner/app'
const SHA = 'a'.repeat(40)
const realFetch = globalThis.fetch
let calls

function payload(changes = {}) {
  return {
    action: 'created',
    repository: { full_name: REPO },
    issue: { number: 7, pull_request: {} },
    comment: { id: 9, body: '/build', author_association: 'OWNER', ...changes },
  }
}

function answer({ state = 'READY', headRepo = REPO, running = [] } = {}) {
  globalThis.fetch = async (url, { method, body }) => {
    const { pathname } = new URL(url)
    calls.push({ method, pathname, body: body && JSON.parse(body) })
    if (pathname.endsWith('/pulls/7')) return Response.json({ head: { sha: SHA, repo: { full_name: headRepo } } })
    if (pathname === '/v6/deployments') return Response.json({ deployments: running })
    if (method === 'POST' && pathname === '/v13/deployments') return Response.json({ id: 'dpl_1' })
    return Response.json({ readyState: state, url: 'x.vercel.app', inspectorUrl: 'https://vercel.com/log' })
  }
}

const comments = () => calls.filter(({ pathname }) => pathname.endsWith('/issues/7/comments')).map(({ body }) => body.body)

beforeEach(() => {
  calls = []
  Object.assign(process.env, {
    PREVIEW_REPO: REPO,
    PREVIEW_WEBHOOK_SECRET: 'secret',
    PREVIEW_API_URL: 'https://api.example/',
    PREVIEW_VERCEL_PROJECT: 'prj_1',
    PREVIEW_VERCEL_TEAM: 'team_1',
  })
})
afterEach(() => { globalThis.fetch = realFetch })

test('only a trusted /build comment on a pull request starts a build', () => {
  assert.deepEqual(buildRequest('issue_comment', payload(), REPO), { pr: 7, commentId: 9 })
  assert.deepEqual(buildRequest('issue_comment', payload({ body: '/build \r\nplease' }), REPO), { pr: 7, commentId: 9 })
  assert.equal(buildRequest('issue_comment', payload({ body: '/builder' }), REPO), null)
  assert.equal(buildRequest('issue_comment', payload({ author_association: 'CONTRIBUTOR' }), REPO), null)
  assert.equal(buildRequest('issue_comment', { ...payload(), issue: { number: 7 } }, REPO), null)
  assert.equal(buildRequest('issue_comment', { ...payload(), action: 'edited' }, REPO), null)
  assert.equal(buildRequest('issue_comment', payload(), 'someone/else'), null)
  assert.equal(buildRequest('push', payload(), REPO), null)
})

test('a request without a valid signature is refused', async () => {
  const send = (body, signature) =>
    POST(new Request('https://bot.example/api/github', {
      method: 'POST', body, headers: { 'x-github-event': 'ping', 'x-hub-signature-256': signature },
    }))
  const signature = `sha256=${createHmac('sha256', 'secret').update('{}').digest('hex')}`
  assert.equal((await send('{}', signature)).status, 200)
  assert.equal((await send('{} ', signature)).status, 401)
  assert.equal((await send('{}', 'sha256=nope')).status, 401)
  process.env.PREVIEW_WEBHOOK_SECRET = ''
  assert.equal((await send('{}', signature)).status, 401)
})

test('a finished build posts its link', async () => {
  answer()
  await runPreview({ pr: 7, commentId: 9 })
  assert.deepEqual(comments(), ['Preview of `aaaaaaa`: https://x.vercel.app'])
  assert.ok(calls.some(({ pathname }) => pathname.endsWith('/issues/comments/9/reactions')))
})

test('a failed build links to its log', async () => {
  answer({ state: 'ERROR' })
  await runPreview({ pr: 7, commentId: 9 })
  assert.deepEqual(comments(), ['Preview of `aaaaaaa` failed to build. See the [log](https://vercel.com/log).'])
})

test('a newer /build cancels the running one for that pull request only', async () => {
  answer({ running: [{ uid: 'old', meta: { previewPr: '7' } }, { uid: 'other', meta: { previewPr: '8' } }] })
  await runPreview({ pr: 7, commentId: 9 })
  assert.deepEqual(calls.filter(({ method }) => method === 'PATCH').map(({ pathname }) => pathname), ['/v12/deployments/old/cancel'])
})

test('a cancelled build says nothing', async () => {
  answer({ state: 'CANCELED' })
  await runPreview({ pr: 7, commentId: 9 })
  assert.deepEqual(comments(), [])
})

test('forks are not built', async () => {
  answer({ headRepo: 'stranger/app' })
  await runPreview({ pr: 7, commentId: 9 })
  assert.deepEqual(comments(), ['Previews only build branches of this repository, not forks.'])
  assert.ok(!calls.some(({ pathname }) => pathname === '/v13/deployments'))
})

test('a deployment never carries secrets and proxies the API', () => {
  process.env.PREVIEW_VERCEL_TOKEN = 'vercel-secret'
  process.env.PREVIEW_GITHUB_TOKEN = 'github-secret'
  const deployment = deploymentFor({ pr: 7, sha: SHA })
  assert.doesNotMatch(JSON.stringify(deployment), /-secret/)
  assert.equal(JSON.parse(deployment.files[0].data).rewrites[0].destination, 'https://api.example/api/:path*')
  assert.throws(() => deploymentFor({ pr: 7, sha: '$(id)' }))
})
