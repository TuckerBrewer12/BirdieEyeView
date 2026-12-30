import { vercel } from '../lib/clients.js'
import { runPreview } from '../lib/preview.js'

const started = Date.now()
const deployment = await runPreview({ pr: Number(process.env.PR_NUMBER) })
console.log(`${deployment?.readyState} after ${Math.round((Date.now() - started) / 1000)} s`)
if (deployment) {
  const events = await vercel(`/v3/deployments/${deployment.id}/events?builds=1&limit=-1`)
  for (const event of events) console.log(new Date(event.created ?? event.date).toISOString(), event.text ?? event.payload?.text ?? '')
}
if (deployment?.readyState !== 'READY') process.exitCode = 1
