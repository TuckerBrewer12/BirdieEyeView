import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/lib/api";
import { headStart } from "@/lib/headStart";
import { configureSessionStorage, setSessionToken } from "@/lib/sessionToken";
import { sessionTokenFor } from "@/testing/sessionTokens";
import { prefetchPageData } from "../pageData";

const TOKEN = sessionTokenFor("golfer-1");

let sent: string[];
let offline: boolean;

function open(pathname: string, token: string | null = TOKEN) {
  window.__headStart = headStart("", token, pathname);
  const early = sent;
  sent = [];
  return early;
}

beforeEach(() => {
  sent = [];
  offline = false;
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    sent.push(`${init?.method ?? "GET"} ${String(input)}`);
    if (offline) throw new TypeError("Failed to fetch");
    return Response.json({ from: sent.length });
  });
  const stored = new Map<string, string>();
  configureSessionStorage({
    getItem: (key) => stored.get(key) ?? null,
    setItem: (key, value) => void stored.set(key, value),
    removeItem: (key) => void stored.delete(key),
  });
  setSessionToken(TOKEN);
});

afterEach(() => {
  configureSessionStorage(null);
  delete window.__headStart;
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("asking the API while the code downloads", () => {
  it.each(["/", "/rounds", "/rounds/r-1", "/courses", "/courses/c-1", "/analytics", "/career"])(
    "%s uses every early answer and asks for none of them again",
    async (pathname) => {
      const early = open(pathname);
      expect(early.length).toBeGreaterThan(1);

      await api.getAuthSession();
      await prefetchPageData(new QueryClient(), "golfer-1", pathname);

      expect(window.__headStart?.replies.size).toBe(0);
      expect(sent.filter((request) => early.includes(request))).toEqual([]);
    },
  );

  it("uses an early answer once, then asks again", async () => {
    open("/");
    await api.getDashboard("golfer-1");
    await api.getDashboard("golfer-1");
    expect(sent).toEqual(["GET /api/stats/dashboard/golfer-1"]);
  });

  it.each([
    ["signed out", null],
    ["with an expired sign-in", sessionTokenFor("golfer-1", -1)],
  ])("asks for nothing early %s", (_case, token) => {
    expect(open("/", token)).toEqual([]);
  });

  it("asks only who is signed in on a page without early data", () => {
    expect(open("/settings")).toEqual(["GET /api/auth/me"]);
  });

  it("asks again when the early request failed", async () => {
    offline = true;
    open("/");
    offline = false;
    await api.getDashboard("golfer-1");
    expect(sent).toEqual(["GET /api/stats/dashboard/golfer-1"]);
  });

  it.each([
    ["a change is sent", () => api.deleteRound("r-1")],
    ["someone else signs in", async () => setSessionToken(sessionTokenFor("golfer-2"))],
    ["30 seconds pass", async () => void vi.useFakeTimers({ now: Date.now() + 30_000 })],
  ])("drops early answers once %s", async (_case, happens) => {
    open("/");
    await happens();
    await api.getDashboard("golfer-1");
    expect(sent.at(-1)).toBe("GET /api/stats/dashboard/golfer-1");
  });
});
