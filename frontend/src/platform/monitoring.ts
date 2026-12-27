import {
  type BrowserOptions,
  browserTracingIntegration,
  captureException,
  consoleLoggingIntegration,
  getActiveSpan,
  getRootSpan,
  init,
  setUser,
  spanToJSON,
  updateSpanName,
} from "@sentry/react";
import { apiUrl } from "@/lib/apiBase";
import type { MonitoringEnv } from "./monitoringLoader";

export { captureException } from "@sentry/react";

const ROUTE_SPAN_OPS = new Set(["pageload", "navigation"]);

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

export function traceRate(env: MonitoringEnv): number {
  const configured = Number.parseFloat(env.VITE_SENTRY_TRACES_SAMPLE_RATE ?? "");
  return Number.isFinite(configured) && configured >= 0 && configured <= 1 ? configured : 1;
}

export function monitoringOptions(env: MonitoringEnv): BrowserOptions | null {
  const dsn = env.VITE_SENTRY_DSN?.trim();
  if (!dsn) return null;
  return {
    dsn,
    environment: env.VITE_SENTRY_ENVIRONMENT || (env.PROD ? "production" : "development"),
    release: env.VITE_SENTRY_RELEASE || undefined,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
    },
    tracesSampleRate: traceRate(env),
    tracePropagationTargets: [/^\/api\//, new RegExp(`^${escapeRegExp(apiUrl("/api/"))}`)],
    integrations: [browserTracingIntegration(), consoleLoggingIntegration({ levels: ["warn", "error"] })],
  };
}

export function startMonitoring(env: MonitoringEnv): void {
  const options = monitoringOptions(env);
  if (options) init(options);
}

export function identifyUser(userId: string | null): void {
  setUser(userId ? { id: userId } : null);
}

export function reportCrash(error: unknown): void {
  captureException(error);
}

export function nameRoute(route: string): void {
  const active = getActiveSpan();
  if (!active) return;
  const root = getRootSpan(active);
  if (!ROUTE_SPAN_OPS.has(String(spanToJSON(root).attributes["sentry.op"]))) return;
  updateSpanName(root, route);
  root.setAttribute("sentry.source", "route");
}
