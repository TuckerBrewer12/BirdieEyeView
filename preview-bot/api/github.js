import { waitUntil } from '@vercel/functions'
import { buildRequest, isFromGitHub } from '../lib/command.js'
import { runPreview } from '../lib/preview.js'

export async function POST(request) {
  const body = await request.text()
  if (!isFromGitHub(body, request.headers.get('x-hub-signature-256'), process.env.PREVIEW_WEBHOOK_SECRET)) {
    return new Response('Bad signature', { status: 401 })
  }
  const command = buildRequest(request.headers.get('x-github-event'), JSON.parse(body), process.env.PREVIEW_REPO)
  if (!command) return new Response('Ignored')
  waitUntil(runPreview(command))
  return new Response('Building', { status: 202 })
}
