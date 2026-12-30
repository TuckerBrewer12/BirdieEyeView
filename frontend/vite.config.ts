import { readFile } from 'node:fs/promises'
import { defineConfig } from 'vitest/config'
import { createServer, transformWithEsbuild, type ConfigEnv, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import istanbul from 'vite-plugin-istanbul'
import { sentryVitePlugin } from '@sentry/vite-plugin'
import path from 'path'
import { createHash } from 'crypto'
import { readdirSync, readFileSync } from 'fs'
import { apiUrl, configureApiBaseUrl } from './src/lib/apiBase'

const collectCoverage = process.env.VITE_COVERAGE === 'true'
const sentryRelease = process.env.RAILWAY_GIT_COMMIT_SHA || ''
const sentryEnvironment = process.env.VITE_SENTRY_ENVIRONMENT || process.env.RAILWAY_ENVIRONMENT_NAME || ''
const uploadSourceMaps = Boolean(process.env.SENTRY_AUTH_TOKEN && sentryRelease)

function sentrySourceMaps(): Plugin[] {
  return sentryVitePlugin({
    org: 'birdieeyeview',
    project: 'birdieeyeview-frontend',
    release: { inject: false, deploy: sentryEnvironment ? { env: sentryEnvironment } : false },
    sourcemaps: { delete: true },
    errorHandler: (error) => console.warn(`Sentry source map upload skipped: ${error.message}`),
  })
}

function putReleaseInThePage(): Plugin {
  return {
    name: 'put-release-in-the-page',
    apply: 'build',
    transformIndexHtml: () => [
      { tag: 'script', children: `window.SENTRY_RELEASE=${JSON.stringify({ id: sentryRelease })}`, injectTo: 'head' },
    ],
  }
}

function isBrowserTestBuild({ command, mode }: ConfigEnv): boolean {
  return command === 'build' && mode === 'development'
}

function askApiWhileCodeDownloads(): Plugin {
  const source = path.resolve(__dirname, 'src/lib/headStart.ts')
  return {
    name: 'ask-api-while-code-downloads',
    configResolved: ({ env }) => configureApiBaseUrl(env.VITE_API_BASE_URL),
    async transformIndexHtml(html) {
      const { code } = await transformWithEsbuild(await readFile(source, 'utf8'), source, {
        format: 'iife', globalName: 'early', minify: true, sourcemap: false,
      })
      const start = `early.headStart(${JSON.stringify(apiUrl('/').slice(0, -1))},localStorage.getItem("bev_access_token"),location.pathname)`
      const charset = '<meta charset="UTF-8" />'
      return html.replace(charset, () => `${charset}<script>try{${code.trim()}window.__headStart=${start}}catch{}</script>`)
    },
  }
}

const alias = { '@': path.resolve(__dirname, './src') }

function landingInFirstDownload(): Plugin {
  return {
    name: 'landing-in-first-download',
    apply: (_, { command, mode }) => command === 'build' && mode !== 'native',
    transformIndexHtml: {
      order: 'post',
      async handler(html, { bundle = {} }) {
        const renderer = await createServer({
          root: __dirname,
          configFile: false,
          appType: 'custom',
          logLevel: 'error',
          resolve: { alias },
          server: { middlewareMode: true, hmr: false, ws: false, watch: null },
          optimizeDeps: { noDiscovery: true, include: [] },
        })
        try {
          const { withLandingFirst } = await renderer.ssrLoadModule('/src/pages/landing-page/firstPaint.tsx')
          const styles = Object.values(bundle).filter((file) => file.type === 'asset' && html.includes(`/${file.fileName}`) && file.fileName.endsWith('.css'))
          return withLandingFirst(html, styles.map((file) => String(file.type === 'asset' && file.source)).join(''))
        } finally {
          await renderer.close()
        }
      },
    },
  }
}

function dropBrandHarnessFromBuilds(): Plugin {
  const app = path.resolve(__dirname, 'src/App.tsx')
  const stub = '\0brand-harness-stub'
  let replaced = false
  return {
    name: 'drop-brand-harness-from-builds',
    apply: (_, env) => env.command === 'build' && !isBrowserTestBuild(env),
    enforce: 'pre',
    resolveId(source, importer) {
      if (source !== './brand/BrandHarness' || importer !== app) return null
      replaced = true
      return stub
    },
    load(id) {
      return id === stub ? 'export function BrandHarness() { return null }' : null
    },
    buildEnd(error) {
      if (!error && !replaced) this.error('App.tsx no longer imports ./brand/BrandHarness; update this plugin')
    },
  }
}

// Unit tests run in a US timezone, where UTC midnight is the evening before, so a
// date-only string read as UTC shows up as the wrong day instead of passing on a
// UTC machine. Set before Vitest starts its workers, which inherit it.
if (process.env.VITEST) process.env.TZ = 'America/Los_Angeles'

function savedDataShape(): string {
  const hash = createHash('sha256')
  for (const folder of ['src/types', 'src/domain', 'src/data']) {
    const sources = readdirSync(path.resolve(__dirname, folder)).filter((file) => file.endsWith('.ts')).sort()
    for (const file of sources) hash.update(readFileSync(path.resolve(__dirname, folder, file)))
  }
  return hash.digest('hex').slice(0, 12)
}

function appShellWorker(): Plugin {
  const read = (file: string) => readFileSync(path.resolve(__dirname, 'worker', file), 'utf8')
  return {
    name: 'app-shell-worker',
    apply: (_, { command, mode }) => command === 'build' && mode === 'production',
    enforce: 'post',
    generateBundle: {
      order: 'post',
      handler(_, bundle) {
        const page = bundle['index.html']
        if (page?.type !== 'asset') return this.error('No index.html to keep in the app shell')
        const files = Object.keys(bundle).filter((file) => /^assets\/.*\.(js|css)$/.test(file)).sort().map((file) => `/${file}`)
        const id = createHash('sha256').update(String(page.source)).update(files.join()).digest('hex').slice(0, 12)
        const release = `const RELEASE = ${JSON.stringify({ id, files })};\n`
        this.emitFile({ type: 'asset', fileName: 'sw.js', source: release + read('appShell.js') })
        this.emitFile({ type: 'asset', fileName: 'sw-off.js', source: read('appShellOff.js') })
      },
    },
  }
}

export default defineConfig({
  define: {
    'import.meta.env.VITE_SAVED_DATA_SHAPE': JSON.stringify(process.env.LAST_VISIT_OFF === 'true' ? '' : savedDataShape()),
    __SENTRY_DEBUG__: false,
    'import.meta.env.VITE_SENTRY_ENVIRONMENT': JSON.stringify(sentryEnvironment),
  },
  plugins: [
    dropBrandHarnessFromBuilds(),
    askApiWhileCodeDownloads(),
    landingInFirstDownload(),
    react(),
    tailwindcss(),
    ...(collectCoverage
      ? [
          istanbul({
            include: 'src/**/*',
            exclude: [
              'node_modules/**',
              'src/testing/**',
              'src/**/tests/**',
              'src/**/previews/**',
              'src/**/*.test.*',
              'src/**/*.spec.*',
              'src/**/*.robot.ts',
              'src/**/*Test.*',
            ],
            extension: ['.ts', '.tsx'],
            requireEnv: true,
            checkProd: true,
            forceBuildInstrument: true,
          }),
        ]
      : []),
    ...(sentryRelease ? [putReleaseInThePage()] : []),
    appShellWorker(),
    ...(uploadSourceMaps ? sentrySourceMaps() : []),
  ],
  build: {
    sourcemap: collectCoverage || (uploadSourceMaps && 'hidden'),
    rollupOptions: { output: { experimentalMinChunkSize: 10_000 } },
  },
  resolve: {
    alias,
  },
  test: {
    environment: 'jsdom',
    globals: false,
    setupFiles: ['./src/test-setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}', 'src/**/*Test.{ts,tsx}', 'eslint/**/*.test.js', 'server/**/*.test.js', 'scripts/**/*.test.js', 'worker/**/*.test.js'],
    exclude: ['src/**/*.screenshot.spec.ts', 'src/**/*.ui.spec.ts', 'src/**/*.capture.spec.ts'],
    coverage: {
      provider: 'v8',
      reporter: ['json', 'text'],
      reportsDirectory: './coverage',
      include: ['src/**/*.{ts,tsx}'],
      exclude: [
        'src/**/*.{test,spec}.{ts,tsx}',
        'src/**/*Test.{ts,tsx}',
        'src/**/*.screenshot.spec.ts',
        'src/**/*.ui.spec.ts',
        'src/**/*.capture.spec.ts',
        'src/**/*.robot.ts',
        'src/**/tests/**',
        'src/testing/**',
        'src/brand/previews/**',
        'src/pages/**/previews/**',
        'src/brand/tests/**',
      ],
    },
  },
  server: {
    host: true,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        timeout: 600000,
        proxyTimeout: 600000,
      },
    },
  },
})
