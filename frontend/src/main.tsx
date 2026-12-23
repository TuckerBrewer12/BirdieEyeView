import "./platform/installWebAdapters"
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { SplashScreen } from '@capacitor/splash-screen'
import { LazyMotion, MotionGlobalConfig } from 'framer-motion'
import './index.css'
import App from './App.tsx'
import { ThemeProvider } from './context/ThemeProvider'
import { loadMonitoring } from './platform/monitoringLoader'

loadMonitoring(import.meta.env)

function shouldRetryQuery(failureCount: number, error: unknown): boolean {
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

const loadMotionFeatures = () => import('./app/motionFeatures').then((features) => features.default)

void SplashScreen.hide()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LazyMotion features={loadMotionFeatures} strict>
      <QueryClientProvider client={queryClient}>
        <ThemeProvider>
          <App />
        </ThemeProvider>
      </QueryClientProvider>
    </LazyMotion>
  </StrictMode>,
)
