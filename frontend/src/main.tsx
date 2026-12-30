import "./platform/installWebAdapters"
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryCache, QueryClient, QueryClientProvider, onlineManager } from '@tanstack/react-query'
import { SplashScreen } from '@capacitor/splash-screen'
import { MotionGlobalConfig } from 'framer-motion'
import './index.css'
import { keepLastVisit } from './data/lastVisit'
import App from './App.tsx'
import { ThemeProvider } from './context/ThemeProvider'
import { whenStyled } from './platform/whenStyled'
import { recoverQueries } from './data/recoverQueries'
import { loadMonitoring } from './platform/monitoringLoader'
import { reportQueryErrors } from './platform/reportQueryErrors'
import { isMissingOrForbidden } from './lib/userFacingErrors'

loadMonitoring(import.meta.env)

function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (isMissingOrForbidden(error)) return false;

  const message = (error instanceof Error ? error.message : String(error || "")).toLowerCase();

  if (
    message.includes("not authenticated") ||
    message.includes("invalid or expired token") ||
    message.includes("forbidden") ||
    message.includes("returned html instead of json")
  ) {
    return false;
  }

  return failureCount < 1;
}

const KEPT_READY_MS = 24 * 60 * 60_000
function noticeOffline(): void {
  if (!navigator.onLine) onlineManager.setOnline(false)
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: noticeOffline }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      gcTime: KEPT_READY_MS,
      retry: shouldRetryQuery,
      refetchOnWindowFocus: false,
    },
  },
})

const lastVisit = keepLastVisit(queryClient, import.meta.env.VITE_SAVED_DATA_SHAPE as string)

MotionGlobalConfig.skipAnimations = navigator.webdriver
reportQueryErrors(queryClient)
recoverQueries(queryClient)

void SplashScreen.hide()

whenStyled(() => createRoot(document.getElementById('root')!, {
  onUncaughtError: (error) => {
    lastVisit.pageCrashed()
    reportError(error)
  },
}).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <App lastVisit={lastVisit} />
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
))
