import { defineConfig } from 'vitest/config'
import { createServer } from 'vite'
import type { ConfigEnv, Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import istanbul from 'vite-plugin-istanbul'
import { sentryVitePlugin } from '@sentry/vite-plugin'
import path from 'path'

const collectCoverage = process.env.VITE_COVERAGE === 'true'
const sentryRelease = process.env.VITE_SENTRY_RELEASE || process.env.RAILWAY_GIT_COMMIT_SHA || ''
const sentryEnvironment = process.env.VITE_SENTRY_ENVIRONMENT || process.env.RAILWAY_ENVIRONMENT_NAME || ''
const uploadSourceMaps = Boolean(process.env.SENTRY_AUTH_TOKEN && sentryRelease)

function sentrySourceMaps(): Plugin[] {
  return sentryVitePlugin({
    org: 'birdieeyeview',
    project: 'birdieeyeview-frontend',
    release: { deploy: sentryEnvironment ? { env: sentryEnvironment } : false },
    sourcemaps: { delete: true },
    errorHandler: (error) => console.warn(`Sentry source map upload skipped: ${error.message}`),
  })
}

function isBrowserTestBuild({ command, mode }: ConfigEnv): boolean {
  return command === 'build' && mode === 'development'
}

function bundleFontsForBrowserTests(): Plugin {
  const googleFonts = /<link\b[^>]*https:\/\/fonts\.[^>]*>\s*/g
  return {
    name: 'bundle-fonts-for-browser-tests',
    apply: (_, env) => isBrowserTestBuild(env),
    transformIndexHtml: {
      order: 'pre',
      handler: (html) => ({
        html: html.replace(googleFonts, ''),
        tags: [{ tag: 'link', attrs: { rel: 'stylesheet', href: '/src/testing/fonts/fonts.css' }, injectTo: 'head-prepend' }],
      }),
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

export default defineConfig({
  define: {
    __SENTRY_DEBUG__: false,
    'import.meta.env.VITE_SENTRY_RELEASE': JSON.stringify(sentryRelease),
    'import.meta.env.VITE_SENTRY_ENVIRONMENT': JSON.stringify(sentryEnvironment),
  },
  plugins: [
    bundleFontsForBrowserTests(),
    dropBrandHarnessFromBuilds(),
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
    include: ['src/**/*.{test,spec}.{ts,tsx}', 'src/**/*Test.{ts,tsx}', 'eslint/**/*.test.js', 'server/**/*.test.js', 'scripts/**/*.test.js'],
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
