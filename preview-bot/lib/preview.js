import { setTimeout as sleep } from 'node:timers/promises'
import { github, vercel } from './clients.js'
import { deploymentFor } from './deployment.js'

const POLL_MS = 1000
const GIVE_UP_MS = 280_000
const RUNNING = 'BUILDING,INITIALIZING,QUEUED'

export async function runPreview({ pr, commentId }) {
  const started = Date.now()
  let sha
  try {
    const [pull] = await Promise.all([
      github(`/pulls/${pr}`),
      commentId && github(`/issues/comments/${commentId}/reactions`, { content: '+1' }),
    ])
    if (pull.head.repo?.full_name !== process.env.PREVIEW_REPO) {
      await comment(pr, 'Previews only build branches of this repository, not forks.')
      return null
    }
    sha = pull.head.sha
    await cancelOlderBuilds(pr)
    const created = await vercel('/v13/deployments?skipAutoDetectionConfirmation=1', {
      method: 'POST',
      body: deploymentFor({ pr, sha }),
    })
    const done = await finished(created.id, started + GIVE_UP_MS)
    if (done.readyState === 'CANCELED') return done
    await comment(pr, resultText(sha, done))
    return done
  } catch (error) {
    console.error(error)
    await comment(pr, `Preview${sha ? ` of \`${sha.slice(0, 7)}\`` : ''} failed to start: ${error.message}`)
    throw error
  }
}

export function resultText(sha, { readyState, url, inspectorUrl }) {
  const name = `Preview of \`${sha.slice(0, 7)}\``
  if (readyState === 'READY') return `${name}: https://${url}`
  if (readyState === 'ERROR') return `${name} failed to build. See the [log](${inspectorUrl}).`
  return `${name} is taking longer than usual. Follow it [on Vercel](${inspectorUrl}).`
}

async function cancelOlderBuilds(pr) {
  const { deployments } = await vercel(`/v6/deployments?projectId=${process.env.PREVIEW_VERCEL_PROJECT}&state=${RUNNING}`)
  const older = deployments.filter(({ meta }) => meta?.previewPr === String(pr))
  await Promise.allSettled(older.map(({ uid }) => vercel(`/v12/deployments/${uid}/cancel`, { method: 'PATCH' })))
}

async function finished(id, deadline) {
  let deployment
  do {
    await sleep(POLL_MS)
    deployment = await vercel(`/v13/deployments/${id}`)
  } while (!['READY', 'ERROR', 'CANCELED'].includes(deployment.readyState) && Date.now() < deadline)
  return deployment
}

function comment(pr, body) {
  return github(`/issues/${pr}/comments`, { body })
}
