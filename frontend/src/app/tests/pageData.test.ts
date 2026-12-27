import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { queryKeys } from "@/data/queryKeys";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { halfMoonBayAnalytics } from "@/testing/fixtures/courseAnalytics";
import { storedRounds } from "@/testing/fixtures/rounds";
import { prefetchLastPlayedCourses, prefetchLatestRounds, prefetchPageData } from "../pageData";

class FakeServer {
  readonly paths: string[] = [];
  scoringGoal: number | null = 85;

  constructor(body: unknown = []) {
    vi.stubGlobal("fetch", (input: RequestInfo | URL) => {
      const { pathname } = new URL(String(input), "http://app.test");
      this.paths.push(pathname);
      const isGolfer = pathname === "/api/users/u1";
      return Promise.resolve(Response.json(isGolfer ? { scoring_goal: this.scoringGoal } : body));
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

  it("asks for the dashboard's goal progress once the goal is known", async () => {
    await prefetchPageData(client, "u1", "/");

    expect(server.paths).toEqual(["/api/stats/dashboard/u1", "/api/users/u1", "/api/stats/u1/goal-report"]);
  });

  it("asks for no goal progress when no goal is set", async () => {
    server.scoringGoal = null;
    await prefetchPageData(client, "u1", "/");

    expect(server.paths).toEqual(["/api/stats/dashboard/u1", "/api/users/u1"]);
  });

  it("asks for what Settings reads", async () => {
    await prefetchPageData(client, "u1", "/settings");

    expect(server.paths).toEqual(["/api/users/u1"]);
  });

  it("asks for the round in the path and its comparison together", async () => {
    await prefetchPageData(client, "u1", "/rounds/r9");

    expect(server.paths).toEqual(["/api/rounds/r9", "/api/stats/compare/u1/r9"]);
  });

  it("asks for nothing on a page it doesn't know", async () => {
    await prefetchPageData(client, "u1", "/scan");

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

  it("asks for the five newest rounds, then the comparisons of the first three, once", async () => {
    const [round] = await repository.getRoundsForUser();
    const days = ["2026-05-01", "2026-05-07", "2026-05-03", null, "2026-05-06", "2026-05-02", "2026-05-05"];
    const listed = days.map((date, i) => ({ ...round, id: `r${i}`, date }));
    client.setQueryData(queryKeys.rounds("u1"), listed);

    await prefetchLatestRounds(client, "u1");
    await prefetchLatestRounds(client, "u1");

    expect(server.paths).toEqual([
      ...["r1", "r4", "r6", "r2", "r5"].map((id) => `/api/rounds/${id}`),
      ...["r1", "r4", "r6"].map((id) => `/api/stats/compare/u1/${id}`),
    ]);
  });

  it("asks for nothing while the list of rounds isn't loaded", async () => {
    await prefetchLatestRounds(client, "u1");

    expect(server.paths).toEqual([]);
  });
});

describe("prefetchLastPlayedCourses", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("asks for the three last played courses, and skips the ones already loaded", async () => {
    const server = new FakeServer(halfMoonBayAnalytics);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const [round] = await new FakeRoundsRepository({ rounds: storedRounds }).getRoundsForUser();
    const courseIds = ["c1", "c2", "c1", null, "c3", "c4", "c5", "c6"];
    client.setQueryData(
      queryKeys.rounds("u1"),
      courseIds.map((courseId, i) => ({ ...round, id: `r${i}`, course: courseId && { id: courseId, name: null }, date: `2026-05-${20 - i}` })),
    );
    client.setQueryData(queryKeys.courseAnalytics("u1", "c3"), {});

    await prefetchLastPlayedCourses(client, "u1");

    expect(server.paths.filter((path) => path.startsWith("/api/courses/"))).toEqual(
      ["c1", "c2"].map((id) => `/api/courses/${id}`),
    );
  });
});
