import { createHmac, timingSafeEqual } from 'node:crypto'

const TRUSTED = ['OWNER', 'MEMBER', 'COLLABORATOR']

export function isFromGitHub(body, signature, secret) {
  if (!secret || !signature) return false
  const expected = Buffer.from(`sha256=${createHmac('sha256', secret).update(body).digest('hex')}`)
  const received = Buffer.from(signature)
  return expected.length === received.length && timingSafeEqual(expected, received)
}

export function buildRequest(event, payload, repo) {
  if (event !== 'issue_comment' || payload.action !== 'created') return null
  if (payload.repository.full_name !== repo || !payload.issue.pull_request) return null
  if (!TRUSTED.includes(payload.comment.author_association)) return null
  if (payload.comment.body.split('\n')[0].trimEnd() !== '/build') return null
  return { pr: payload.issue.number, commentId: payload.comment.id }
}
