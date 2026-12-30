import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { HttpError, NoAnswerError } from "@/lib/userFacingErrors";
import { recoverQueries } from "../recoverQueries";

let health: () => Response;
let healthChecks: number;
let client: QueryClient;
let stopWatching: () => void;

const ready = () => Response.json({ status: "ok", database: true });
const badGateway = () => new Response("<html>", { status: 502 });

function show(answer: () => Promise<string>): { asked: () => number; data: () => string | undefined } {
  let asked = 0;
  const observer = new QueryObserver(client, {
    queryKey: ["career"],
    queryFn: () => {
      asked += 1;
      return answer();
    },
  });
  stopWatching = observer.subscribe(() => undefined);
  return { asked: () => asked, data: () => observer.getCurrentResult().data };
}

beforeEach(() => {
  vi.useFakeTimers();
  healthChecks = 0;
  vi.stubGlobal("fetch", async () => {
    healthChecks += 1;
    return health();
  });
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  recoverQueries(client);
});

afterEach(() => {
  stopWatching();
  client.clear();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("a page that failed while the server was away", () => {
  it.each([
    ["the server can't be reached", new NoAnswerError("no answer")],
    ["the server is restarting", new HttpError(502, "bad gateway")],
    ["the server has no database", new HttpError(503, "unavailable")],
  ])("loads by itself once the server is back, after %s", async (_name, error) => {
    let away = true;
    health = badGateway;
    const page = show(async () => {
      if (away) throw error;
      return "2 eagles";
    });

    await vi.advanceTimersByTimeAsync(10_000);
    expect(page.asked()).toBe(1);

    away = false;
    health = ready;
    await vi.advanceTimersByTimeAsync(4_000);
    expect(page.data()).toBe("2 eagles");

    const checks = healthChecks;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(healthChecks).toBe(checks);
    expect(page.asked()).toBe(2);
  });

  it("isn't asked for again while the server is up without its database", async () => {
    health = () => Response.json({ status: "degraded", database: false });
    const page = show(() => Promise.reject(new HttpError(503, "unavailable")));

    await vi.advanceTimersByTimeAsync(30_000);

    expect(healthChecks).toBeGreaterThan(5);
    expect(page.asked()).toBe(1);
  });

  it("recovers from a second outage too", async () => {
    let away = true;
    health = ready;
    const page = show(async () => {
      if (away) throw new NoAnswerError("no answer");
      return "2 eagles";
    });
    away = false;
    await vi.advanceTimersByTimeAsync(4_000);

    away = true;
    await client.refetchQueries();
    const asked = page.asked();
    away = false;
    await vi.advanceTimersByTimeAsync(4_000);

    expect(page.asked()).toBe(asked + 1);
    expect(client.getQueryState(["career"])?.status).toBe("success");
  });

  it("is left alone once the golfer has moved on", async () => {
    health = ready;
    const page = show(() => Promise.reject(new NoAnswerError("no answer")));
    await vi.advanceTimersByTimeAsync(0);
    stopWatching();

    await vi.advanceTimersByTimeAsync(30_000);

    expect(page.asked()).toBe(1);
    expect(healthChecks).toBe(0);
  });
});

it.each([
  ["missing", new HttpError(404, "Not found")],
  ["broken on the server", new HttpError(500, "boom")],
  ["a mistake in the app", new TypeError("x is undefined")],
])("a page that is %s isn't asked for again", async (_name, error) => {
  health = ready;
  const page = show(() => Promise.reject(error));

  await vi.advanceTimersByTimeAsync(30_000);

  expect(page.asked()).toBe(1);
  expect(healthChecks).toBe(0);
});
