import "./platform/installWebAdapters"
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { SplashScreen } from '@capacitor/splash-screen'
import { MotionGlobalConfig } from 'framer-motion'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from './context/ThemeProvider'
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

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: shouldRetryQuery,
      refetchOnWindowFocus: false,
    },
  },
})

MotionGlobalConfig.skipAnimations = navigator.webdriver
reportQueryErrors(queryClient)
recoverQueries(queryClient)

void SplashScreen.hide()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <App />
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
)
