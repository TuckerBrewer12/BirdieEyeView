import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { configureApiBaseUrl } from "./apiBase";
import { CHECK_EVERY_MS } from "./connectionCheck";
import { fetchWithUserFacingError } from "./userFacingErrors";

type Sent = { url: string; method: string; credentials?: string; signal?: AbortSignal | null };

let sent: Sent[];
let answer: (path: string) => void;

const checks = () => sent.filter(({ url }) => url.endsWith("/api/health"));

beforeEach(() => {
  vi.useFakeTimers();
  sent = [];
  const waiting = new Map<string, (response: Response) => void>();
  answer = (path) => waiting.get(path)?.(new Response("{}"));
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    sent.push({ url, method: init?.method ?? "GET", credentials: init?.credentials, signal: init?.signal });
    return new Promise<Response>((resolve) => waiting.set(url, resolve));
  });
});

afterEach(() => {
  configureApiBaseUrl("");
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("a request with no answer yet", () => {
  it("checks the connection once the answer is late, and again while it stays late", async () => {
    const reply = fetchWithUserFacingError("/api/courses/1");

    vi.advanceTimersByTime(CHECK_EVERY_MS - 1);
    expect(checks()).toEqual([]);

    vi.advanceTimersByTime(1);
    expect(checks()).toMatchObject([{ url: "/api/health", method: "HEAD", credentials: "include" }]);

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(2);

    answer("/api/courses/1");
    await reply;
    vi.advanceTimersByTime(CHECK_EVERY_MS * 3);
    expect(checks()).toHaveLength(2);
    expect(checks().every(({ signal }) => signal?.aborted)).toBe(true);
  });

  it("shares one check between requests that wait together", async () => {
    const replies = ["/api/courses/1", "/api/courses/2"].map((path) => fetchWithUserFacingError(path));

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(1);

    answer("/api/courses/1");
    await replies[0];
    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(2);

    answer("/api/courses/2");
    await Promise.all(replies);
  });

  it("also checks the connection the browser uses for permission requests when the API is on another address", async () => {
    configureApiBaseUrl("https://api.example.com");
    const reply = fetchWithUserFacingError("/api/courses/1");

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks().map(({ url, credentials }) => [url, credentials])).toEqual([
      ["https://api.example.com/api/health", "include"],
      ["https://api.example.com/api/health", "omit"],
    ]);

    answer("/api/courses/1");
    await reply;
  });

  it("checks for a POST that saves nothing, such as reading a card", async () => {
    const reply = api.extractScan({ user_context: "Tucker" });

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(1);

    answer("/api/scan/extract");
    await reply;
  });

  it("checks while a round is linked to a course, which gives the same round when sent twice", async () => {
    const reply = api.linkCourse("r1", "c1");

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(1);

    answer("/api/rounds/r1/link-course");
    await reply;
  });

  it("checks while a scanned round is saved, because its key keeps it from being saved twice", async () => {
    const reply = api.saveScan({ user_id: "u1", hole_scores: [{ hole_number: 1, strokes: 4 }] }, "key-1");

    vi.advanceTimersByTime(CHECK_EVERY_MS);
    expect(checks()).toHaveLength(1);

    answer("/api/scan/save");
    await reply;
  });

  it("never checks for any other POST, which the browser could then send twice", async () => {
    const reply = fetchWithUserFacingError("/api/users/me/friends", { method: "POST" });

    vi.advanceTimersByTime(CHECK_EVERY_MS * 3);
    expect(checks()).toEqual([]);

    answer("/api/users/me/friends");
    await reply;
  });
});
