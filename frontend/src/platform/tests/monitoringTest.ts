import {
  browserTracingIntegration,
  captureException,
  close,
  createTransport,
  flush,
  getActiveSpan,
  init,
  spanToJSON,
  startSpan,
} from "@sentry/react";
import { afterEach, describe, expect, it } from "vitest";
import { configureApiBaseUrl } from "@/lib/apiBase";
import { createElement } from "react";
import { Route, createRoutesFromChildren } from "react-router-dom";
import { monitoringOptions, nameRoute, scrubSpan, traceRate } from "../monitoring";
import { loadMonitoring, whenMonitoring } from "../monitoringLoader";
import { routeName } from "../routeName";

const DSN = "https://key@o1.ingest.sentry.io/2";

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
  configureApiBaseUrl(undefined);
  window.history.replaceState(null, "", "/");
});

describe("monitoringOptions", () => {
  it("stays off without a DSN", () => {
    expect(monitoringOptions({})).toBeNull();
    expect(monitoringOptions({ VITE_SENTRY_DSN: "  " })).toBeNull();
  });

  it("names the environment and release from the build", () => {
    const options = monitoringOptions({ VITE_SENTRY_DSN: DSN, VITE_SENTRY_RELEASE: "abc123", PROD: true });
    expect(options?.environment).toBe("production");
    expect(options?.release).toBe("abc123");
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

  it("drops query strings from span names and URL attributes", () => {
    const span = scrubSpan({
      trace_id: "t", span_id: "s", name: "GET https://api.example.com/api/auth/verify?token=abc",
      start_timestamp: 0, status: "ok", is_segment: false,
      attributes: { "url.full": "https://api.example.com/api/auth/verify?token=abc", "url.query": "token=abc" },
    });

    expect(span.name).toBe("GET https://api.example.com/api/auth/verify");
    expect(span.attributes).toEqual({ "url.full": "https://api.example.com/api/auth/verify" });
  });
});

describe("route names", () => {
  const routes = createRoutesFromChildren([
    createElement(Route, { key: "home", path: "/", element: null }),
    createElement(Route, { key: "round", path: "/rounds/:roundId", element: null }),
    createElement(Route, { key: "rest", path: "*", element: null }),
  ]);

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

  it("names a page by its route pattern, not its ids", () => {
    expect(routeName(routes, { pathname: "/rounds/9f1c" })).toBe("/rounds/:roundId");
    expect(routeName(routes, { pathname: "/" })).toBe("/");
    expect(routeName(routes, { pathname: "/nowhere/7" })).toBe("/*");
    expect(routeName([], { pathname: "/nowhere/7" })).toBe("/nowhere/7");
  });

  it("renames the page-load span to the route", () => {
    const { transport } = captureEnvelopes();
    init({ ...monitoringOptions({ VITE_SENTRY_DSN: DSN })!, transport, integrations: [] });

    const name = startSpan({ name: "/rounds/9f1c", op: "pageload" }, (span) => {
      nameRoute("/rounds/:roundId");
      return spanToJSON(span).name;
    });

    expect(name).toBe("/rounds/:roundId");
  });

  it("leaves other spans alone", () => {
    const { transport } = captureEnvelopes();
    init({ ...monitoringOptions({ VITE_SENTRY_DSN: DSN })!, transport, integrations: [] });

    const name = startSpan({ name: "GET /api/rounds", op: "http.client" }, (span) => {
      nameRoute("/rounds/:roundId");
      return spanToJSON(span).name;
    });

    expect(name).toBe("GET /api/rounds");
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
});
