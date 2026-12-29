import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryKeys } from "@/data/queryKeys";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { storedRounds } from "@/testing/fixtures/rounds";
import { prefetchLatestRounds, prefetchPageData } from "../pageData";

class FakeServer {
  readonly paths: string[] = [];

  constructor(body: unknown = []) {
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      this.paths.push(new URL(String(input), "http://app.test").pathname);
      return Promise.resolve(Response.json(body));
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

    expect(server.paths).toEqual(["/api/rounds/r9"]);
  });

  it("asks for nothing on a page it doesn't know", async () => {
    await prefetchPageData(client, "u1", "/settings");

    expect(server.paths).toEqual([]);
  });
});

describe("prefetchLatestRounds", () => {
  let server: FakeServer;
  let client: QueryClient;

  const repository = new FakeRoundsRepository({ rounds: storedRounds });

  beforeEach(() => {
    server = new FakeServer(repository.store.getRound(storedRounds[0].id));
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  });

  afterEach(() => vi.unstubAllGlobals());

  it("asks for the five newest rounds, once", async () => {
    const [round] = await repository.getRoundsForUser();
    const days = ["2026-05-01", "2026-05-07", "2026-05-03", null, "2026-05-06", "2026-05-02", "2026-05-05"];
    const listed = days.map((date, i) => ({ ...round, id: `r${i}`, date }));
    client.setQueryData(queryKeys.rounds("u1"), listed);

    await prefetchLatestRounds(client, "u1");
    await prefetchLatestRounds(client, "u1");

    expect(server.paths).toEqual(["r1", "r4", "r6", "r2", "r5"].map((id) => `/api/rounds/${id}`));
  });

  it("asks for nothing while the list of rounds isn't loaded", async () => {
    await prefetchLatestRounds(client, "u1");

    expect(server.paths).toEqual([]);
  });
});
