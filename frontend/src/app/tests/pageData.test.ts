import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { prefetchPageData } from "../pageData";

class FakeServer {
  readonly paths: string[] = [];

  constructor() {
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      this.paths.push(new URL(String(input), "http://app.test").pathname);
      return Promise.resolve(Response.json([]));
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

  it("fills in the round from the path", async () => {
    await prefetchPageData(client, "u1", "/rounds/r9");

    expect(server.paths).toEqual(["/api/v1/me/rounds/r9"]);
  });

  it("asks for nothing on a page it doesn't know", async () => {
    await prefetchPageData(client, "u1", "/settings");

    expect(server.paths).toEqual([]);
  });
});
