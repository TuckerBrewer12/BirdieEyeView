const BUILD_SCRIPT = `set -euo pipefail
repo="$1" sha="$2"
curl -fsSL "https://codeload.github.com/$repo/tar.gz/$sha" |
  tar xz --strip-components=2 --exclude='*-snapshots' --exclude='*/frontend/ios' --exclude='*/frontend/android' --wildcards '*/frontend/*'
if [[ "$(< package-lock.json)" != "$(cat node_modules/.preview-lock.json 2>/dev/null)" ]]; then
  npm ci --ignore-scripts --no-audit --no-fund
  cp package-lock.json node_modules/.preview-lock.json
fi
VITE_API_BASE_URL= node node_modules/vite/bin/vite.js build
`

export function deploymentFor({ pr, sha }) {
  if (!/^[0-9a-f]{40}$/.test(sha)) throw new Error('GitHub sent an invalid commit')
  const api = process.env.PREVIEW_API_URL.replace(/\/$/, '')
  const config = {
    framework: null,
    installCommand: '',
    buildCommand: `bash preview-build.sh ${process.env.PREVIEW_REPO} ${sha}`,
    outputDirectory: 'dist',
    rewrites: [
      { source: '/api/:path*', destination: `${api}/api/:path*` },
      { source: '/(.*)', destination: '/index.html' },
    ],
  }
  return {
    name: 'preview',
    project: process.env.PREVIEW_VERCEL_PROJECT,
    meta: { previewPr: String(pr), previewSha: sha },
    files: [
      { file: 'vercel.json', data: JSON.stringify(config) },
      { file: 'preview-build.sh', data: BUILD_SCRIPT },
    ],
  }
}
