import {
  type BrowserOptions,
  type Event,
  type Log,
  consoleLoggingIntegration,
  init,
  reactErrorHandler,
  reactRouterV7BrowserTracingIntegration,
  setUser,
  withSentryReactRouterV7Routing,
} from "@sentry/react";
import { useEffect } from "react";
import {
  Routes,
  createRoutesFromChildren,
  matchRoutes,
  useLocation,
  useNavigationType,
} from "react-router-dom";
import type { RootOptions } from "react-dom/client";
import { apiUrl } from "@/lib/apiBase";

export interface MonitoringEnv {
  VITE_SENTRY_DSN?: string;
  VITE_SENTRY_ENVIRONMENT?: string;
  VITE_SENTRY_RELEASE?: string;
  VITE_SENTRY_TRACES_SAMPLE_RATE?: string;
  PROD?: boolean;
}

type StreamedSpan = Parameters<NonNullable<BrowserOptions["beforeSendSpan"]>>[0];

const URL_FIELDS = ["url", "from", "to", "http.url", "url.full"];
const QUERY_FIELDS = ["http.query", "http.fragment", "url.query", "url.fragment"];

export function withoutQuery(url: string): string {
  return url.split(/[?#]/, 1)[0];
}

function scrubUrlFields(data: Record<string, unknown> | undefined): void {
  if (!data) return;
  for (const field of QUERY_FIELDS) delete data[field];
  for (const field of URL_FIELDS) {
    const value = data[field];
    if (typeof value === "string") data[field] = withoutQuery(value);
  }
}

export function scrubEvent<T extends Event>(event: T): T {
  if (event.request?.url) event.request.url = withoutQuery(event.request.url);
  if (event.request) delete event.request.query_string;
  for (const crumb of event.breadcrumbs ?? []) scrubUrlFields(crumb.data);
  for (const span of event.spans ?? []) scrubUrlFields(span.data as Record<string, unknown>);
  scrubUrlFields(event.contexts?.trace?.data as Record<string, unknown> | undefined);
  return event;
}

export function scrubSpan(span: StreamedSpan): StreamedSpan {
  span.name = span.name.replace(/\?\S*/, "");
  scrubUrlFields(span.attributes);
  return span;
}

export function scrubLog(log: Log): Log {
  scrubUrlFields(log.attributes as Record<string, unknown> | undefined);
  return log;
}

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
    integrations: [
      reactRouterV7BrowserTracingIntegration({
        useEffect,
        useLocation,
        useNavigationType,
        createRoutesFromChildren,
        matchRoutes,
      }),
      consoleLoggingIntegration({ levels: ["warn", "error"] }),
    ],
    beforeSend: scrubEvent,
    beforeSendSpan: scrubSpan,
    beforeSendLog: scrubLog,
  };
}

export function startMonitoring(env: MonitoringEnv): RootOptions {
  const options = monitoringOptions(env);
  if (!options) return {};
  init(options);
  return {
    onUncaughtError: reactErrorHandler(),
    onCaughtError: reactErrorHandler(),
    onRecoverableError: reactErrorHandler(),
  };
}

export function identifyUser(userId: string | null): void {
  setUser(userId ? { id: userId } : null);
}

export const MonitoredRoutes = withSentryReactRouterV7Routing(Routes);
