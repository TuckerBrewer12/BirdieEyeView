import { type BrowserOptions, consoleLoggingIntegration, init, reactRouterV7BrowserTracingIntegration, setUser } from "@sentry/react";
import { useEffect } from "react";
import { createRoutesFromChildren, matchRoutes, useLocation, useNavigationType } from "react-router-dom";
import { apiUrl } from "@/lib/apiBase";
import type { MonitoringEnv } from "./monitoringLoader";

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
      reactRouterV7BrowserTracingIntegration({ useEffect, useLocation, useNavigationType, createRoutesFromChildren, matchRoutes }),
      consoleLoggingIntegration({ levels: ["warn", "error"] }),
    ],
  };
}

export function startMonitoring(env: MonitoringEnv): void {
  const options = monitoringOptions(env);
  if (options) init(options);
}

export function identifyUser(userId: string | null): void {
  setUser(userId ? { id: userId } : null);
}
