import {
  type BrowserOptions,
  type Event,
  type Log,
  browserTracingIntegration,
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

const ROUTE_SPAN_OPS = new Set(["pageload", "navigation"]);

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
    integrations: [browserTracingIntegration(), consoleLoggingIntegration({ levels: ["warn", "error"] })],
    beforeSend: scrubEvent,
    beforeSendSpan: scrubSpan,
    beforeSendLog: scrubLog,
  };
}

export function startMonitoring(env: MonitoringEnv): void {
  const options = monitoringOptions(env);
  if (options) init(options);
}

export function identifyUser(userId: string | null): void {
  setUser(userId ? { id: userId } : null);
}

export function nameRoute(route: string): void {
  const active = getActiveSpan();
  if (!active) return;
  const root = getRootSpan(active);
  if (!ROUTE_SPAN_OPS.has(String(spanToJSON(root).attributes["sentry.op"]))) return;
  updateSpanName(root, route);
  root.setAttribute("sentry.source", "route");
}
