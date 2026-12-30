export function github(path, body) {
  return call(`https://api.github.com/repos/${process.env.PREVIEW_REPO}${path}`, process.env.PREVIEW_GITHUB_TOKEN, {
    method: body ? 'POST' : 'GET',
    body,
  })
}

export function vercel(path, options) {
  const url = new URL(path, 'https://api.vercel.com')
  url.searchParams.set('teamId', process.env.PREVIEW_VERCEL_TEAM)
  return call(url, process.env.PREVIEW_VERCEL_TOKEN, options)
}

async function call(url, token, { method = 'GET', body } = {}) {
  const { host, pathname } = new URL(url)
  const response = await fetch(url, {
    method,
    headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json', 'user-agent': 'preview-bot' },
    body: body && JSON.stringify(body),
  })
  if (!response.ok) {
    console.error(await response.text())
    throw new Error(`${method} ${host}${pathname} answered ${response.status}`)
  }
  return response.json()
}
