import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { prefetchPageData } from "../pageData";

class FakeServer {
  readonly paths: string[] = [];
  readonly urls: string[] = [];
  nextLevelHandicap: number | null = 10;

  constructor() {
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const { pathname, search } = new URL(String(input), "http://app.test");
      this.paths.push(pathname);
      this.urls.push(pathname + search);
      const isAnalytics = pathname.startsWith("/api/stats/analytics/");
      return Promise.resolve(
        Response.json(isAnalytics ? { next_level_handicap: this.nextLevelHandicap } : []),
      );
    });
  }
}

describe("prefetchPageData", () => {
  let server: FakeServer;
  let client: QueryClient;

  beforeEach(() => {
    server = new FakeServer();
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  });

  afterEach(() => vi.unstubAllGlobals());

  it("asks for what the analytics page reads", async () => {
    await prefetchPageData(client, "u1", "/analytics");

    expect(server.paths).toEqual(
      expect.arrayContaining(["/api/stats/analytics/u1", "/api/stats/u1/played-courses", "/api/users/u1"]),
    );
  });

  it("asks for Profile's last 20 rounds, then the handicap they are compared with", async () => {
    await prefetchPageData(client, "u1", "/analytics");

    expect(server.urls).toContain("/api/stats/analytics/u1?limit=20");
    expect(server.urls.at(-1)).toBe("/api/stats/u1/benchmark?against=handicap&limit=20&handicap=10");
  });

  it("asks for no comparison when there is no next handicap to compare with", async () => {
    server.nextLevelHandicap = null;
    await prefetchPageData(client, "u1", "/analytics");

    expect(server.urls).toContain("/api/stats/analytics/u1?limit=20");
    expect(server.paths).not.toContain("/api/stats/u1/benchmark");
  });

  it("fills in the round from the path", async () => {
    await prefetchPageData(client, "u1", "/rounds/r9");

    expect(server.paths).toEqual(["/api/rounds/r9"]);
  });

  it("asks for nothing on a page it doesn't know", async () => {
    await prefetchPageData(client, "u1", "/settings");

    expect(server.paths).toEqual([]);
  });
});
