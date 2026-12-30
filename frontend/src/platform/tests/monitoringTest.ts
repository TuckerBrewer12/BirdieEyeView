import {
  browserTracingIntegration,
  captureException,
  close,
  createTransport,
  flush,
  getActiveSpan,
  getRootSpan,
  init,
  spanToJSON,
} from "@sentry/react";
import { render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { configureApiBaseUrl } from "@/lib/apiBase";
import { createElement } from "react";
import { BrowserRouter, Route } from "react-router-dom";
import { MonitoredRoutes } from "../MonitoredRoutes";
import { monitoringOptions, traceRate } from "../monitoring";
import { loadMonitoring, whenMonitoring } from "../monitoringLoader";

const DSN = "https://key@o1.ingest.sentry.io/2";

function pageName(): string | undefined {
  const span = getActiveSpan();
  return span && spanToJSON(getRootSpan(span)).name;
}

function captureEnvelopes() {
  const sent: string[] = [];
  const transport = () =>
    createTransport({ recordDroppedEvent: () => undefined }, async (request) => {
      sent.push(typeof request.body === "string" ? request.body : new TextDecoder().decode(request.body));
      return { statusCode: 200 };
    });
  return { sent, transport };
}

afterEach(async () => {
  await close();
  vi.unstubAllGlobals();
  configureApiBaseUrl(undefined);
  window.history.replaceState(null, "", "/");
});

describe("monitoringOptions", () => {
  it("stays off without a DSN", () => {
    expect(monitoringOptions({})).toBeNull();
    expect(monitoringOptions({ VITE_SENTRY_DSN: "  " })).toBeNull();
  });

  it("names the environment from the build", () => {
    const options = monitoringOptions({ VITE_SENTRY_DSN: DSN, PROD: true });
    expect(options?.environment).toBe("production");
    expect(monitoringOptions({ VITE_SENTRY_DSN: DSN, VITE_SENTRY_ENVIRONMENT: "pr-12" })?.environment).toBe("pr-12");
  });

  it("propagates traces to the API only, relative or on the configured API host", () => {
    configureApiBaseUrl("https://api.example.com");
    const targets = monitoringOptions({ VITE_SENTRY_DSN: DSN })?.tracePropagationTargets as RegExp[];
    const matches = (url: string) => targets.some((target) => target.test(url));

    expect(matches("/api/rounds/user/1")).toBe(true);
    expect(matches("https://api.example.com/api/scan/extract")).toBe(true);
    expect(matches("https://o1.ingest.sentry.io/api/2/envelope/")).toBe(false);
    expect(matches("https://api.example.com.evil.test/api/x")).toBe(false);
  });
});

describe("traceRate", () => {
  it("defaults to every trace and accepts a rate between 0 and 1", () => {
    expect(traceRate({})).toBe(1);
    expect(traceRate({ VITE_SENTRY_TRACES_SAMPLE_RATE: "0.25" })).toBe(0.25);
    expect(traceRate({ VITE_SENTRY_TRACES_SAMPLE_RATE: "7" })).toBe(1);
  });
});

describe("scrubbing", () => {
  it("sends an error without the page's query string or the user's address", async () => {
    const { sent, transport } = captureEnvelopes();
    init({ ...monitoringOptions({ VITE_SENTRY_DSN: DSN })!, transport, integrations: [] });
    window.history.replaceState(null, "", "/verify-pending?email=golfer%40example.com&code=839201");

    captureException(new Error("reset failed"));
    await flush(2000);

    const envelope = sent.join("\n");
    expect(envelope).toContain("reset failed");
    expect(envelope).toContain("/verify-pending");
    expect(envelope).not.toContain("839201");
    expect(envelope).not.toContain("golfer");
    expect(envelope).not.toContain("ip_address");
  });
});

describe("release", () => {
  it("comes from the page, so a deploy does not rename the app's files", async () => {
    const { sent, transport } = captureEnvelopes();
    vi.stubGlobal("SENTRY_RELEASE", { id: "abc123" });
    init({ ...monitoringOptions({ VITE_SENTRY_DSN: DSN })!, transport, integrations: [] });

    captureException(new Error("chart failed"));
    await flush(2000);

    expect(sent.join("\n")).toContain('"release":"abc123"');
  });
});

describe("traces", () => {
  it("sends a page-load trace without the page's query string", async () => {
    const { sent, transport } = captureEnvelopes();
    window.history.replaceState(null, "", "/verify-pending?email=golfer%40example.com&code=839201");
    init({ ...monitoringOptions({ VITE_SENTRY_DSN: DSN })!, transport, integrations: [browserTracingIntegration()] });

    getActiveSpan()?.end();
    await flush(2000);

    const envelope = sent.join("\n");
    expect(envelope).toContain('"pageload"');
    expect(envelope).toContain("/verify-pending");
    expect(envelope).not.toContain("839201");
    expect(envelope).not.toContain("golfer");
  });
});

describe("loadMonitoring", () => {
  it("loads nothing without a DSN", async () => {
    let used = false;
    loadMonitoring({});
    whenMonitoring(() => {
      used = true;
    });
    await Promise.resolve();
    await Promise.resolve();
    expect(used).toBe(false);
  });

  it("names the page-load trace by its route pattern once the SDK loads after the first render", async () => {
    const realFetch = globalThis.fetch;
    globalThis.fetch = async () => new Response("{}");
    window.history.replaceState(null, "", "/rounds/9f1c");
    loadMonitoring({ VITE_SENTRY_DSN: DSN });

    render(
      createElement(BrowserRouter, null,
        createElement(MonitoredRoutes, null, createElement(Route, { path: "/rounds/:roundId", element: null }))),
    );
    expect(pageName()).toBeUndefined();

    await waitFor(() => expect(pageName()).toBe("/rounds/:roundId"));
    globalThis.fetch = realFetch;
  });
});
