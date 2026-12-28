import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import type { ReactNode } from "react";
import { FakeAnalyticsRepository, type FakeAnalyticsSeed } from "@/testing/fakes/FakeAnalyticsRepository";
import { populatedFriendships } from "@/testing/fixtures/friendships";
import { labAnalytics, labBenchmarks, labGoalReport, labUser } from "@/testing/fixtures/lab";
import { sampleGolfer } from "@/testing/fixtures/sampleGolfer";
import { DEFAULT_FILTERS, type AnalyticsTab } from "../model";
import { PROFILE_FILTERS } from "../profileModel";
import { useAnalyticsPageViewModel } from "../useAnalyticsPageViewModel";

const USER_ID = sampleGolfer.profile.id;
const LINKS = sampleGolfer.playedCourses.find((course) => course.name === "Half Moon Bay Golf Links")!;
const PRESIDIO = sampleGolfer.playedCourses.find((course) => course.name === "Presidio Golf Course")!;

const golfer: FakeAnalyticsSeed = {
  analytics: sampleGolfer.analytics,
  analyticsByCourse: sampleGolfer.analyticsByCourse,
  playedCourses: sampleGolfer.playedCourses,
  user: sampleGolfer.profile,
};

const labGolfer: FakeAnalyticsSeed = {
  analytics: labAnalytics,
  profileAnalytics: labAnalytics,
  user: labUser,
  goalReport: labGoalReport,
  friends: { friendships: populatedFriendships },
  benchmarks: labBenchmarks,
};

function setup(seed: FakeAnalyticsSeed = golfer, configure?: (repository: FakeAnalyticsRepository) => void, tab?: AnalyticsTab) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const repository = new FakeAnalyticsRepository(seed);
  configure?.(repository);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const userId = seed.user?.id ?? USER_ID;
  const { result } = renderHook(() => useAnalyticsPageViewModel(userId, { initialTab: tab, repository }), { wrapper });
  return { client, repository, result };
}

async function loaded(seed?: FakeAnalyticsSeed, configure?: (repository: FakeAnalyticsRepository) => void) {
  const view = setup(seed, configure);
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  return view;
}

describe("useAnalyticsPageViewModel", () => {
  it("opens on Scoring over the last 50 rounds everywhere, with the courses to pick from", async () => {
    const { repository, result } = await loaded();

    expect(repository.requests[0]).toEqual(DEFAULT_FILTERS);
    expect(result.current.tab).toBe("scoring");
    expect(result.current.filtered).toBe(false);
    expect(result.current.analytics?.roundCount).toBe(24);
    expect(result.current.analytics?.headline.map((figure) => figure.metric)).toEqual([
      "scoring_average",
      "gir_percentage",
      "average_putts",
      "scrambling_percentage",
      "three_putt_rate",
    ]);
    await waitFor(() => expect(result.current.playedCourses).toHaveLength(3));
    await waitFor(() => expect(result.current.hasHomeCourse).toBe(true));
  });

  it("reads Profile's last 20 rounds only once it opens", async () => {
    const { repository, result } = await loaded(labGolfer);
    expect(repository.requests).toEqual([DEFAULT_FILTERS]);
    expect(result.current.profile.loading).toBe(true);

    act(() => result.current.setTab("profile"));
    await waitFor(() => expect(repository.requests).toContainEqual(PROFILE_FILTERS));
    act(() => result.current.setTab("scoring"));
    await waitFor(() => expect(result.current.profile.loading).toBe(false));
  });

  it("opens on the section the address names", async () => {
    const { result } = setup(golfer, undefined, "profile");
    expect(result.current.tab).toBe("profile");
  });

  it("loads the figures again for a course, and keeps the last ones up meanwhile", async () => {
    const { repository, result } = await loaded();

    repository.hold();
    act(() => result.current.setCourse(LINKS.id));

    await waitFor(() => expect(repository.requests).toContainEqual({ ...DEFAULT_FILTERS, courseId: LINKS.id }));
    expect(result.current.analytics?.roundCount).toBe(24);
    expect(result.current.filtered).toBe(true);

    act(() => repository.finish());
    await waitFor(() => expect(result.current.analytics?.roundCount).toBe(4));
  });

  it("asks for the round count picked, and that alone doesn't narrow the courses", async () => {
    const { repository, result } = await loaded();

    act(() => result.current.setLimit(10));
    await waitFor(() => expect(repository.requests).toContainEqual({ ...DEFAULT_FILTERS, limit: 10 }));
    expect(result.current.filtered).toBe(false);
  });

  it("shows the empty state when the course has no rounds", async () => {
    const { result } = await loaded();

    act(() => result.current.setCourse(PRESIDIO.id));
    await waitFor(() => expect(result.current.showEmpty).toBe(true));
    expect(result.current.analytics?.roundCount).toBe(0);
  });

  it("offers Scan only when the player has no rounds anywhere, not while a course's empty figures are still up", async () => {
    const { repository, result } = await loaded();

    act(() => result.current.setCourse(PRESIDIO.id));
    act(() => result.current.setLimit(20));
    await waitFor(() => expect(repository.requests).toContainEqual({ ...DEFAULT_FILTERS, courseId: PRESIDIO.id, limit: 20 }));
    await waitFor(() => expect(result.current.showEmpty).toBe(true));
    expect(result.current.offerScan).toBe(false);
    expect(result.current.emptyAtCourse).toBe(true);

    repository.hold();
    act(() => result.current.setCourse(DEFAULT_FILTERS.courseId));
    await waitFor(() => expect(repository.requests).toContainEqual({ ...DEFAULT_FILTERS, limit: 20 }));
    expect(result.current.showEmpty).toBe(true);
    expect(result.current.filtered).toBe(false);
    expect(result.current.offerScan).toBe(false);
    expect(result.current.emptyAtCourse).toBe(true);

    act(() => repository.finish());
    await waitFor(() => expect(result.current.showEmpty).toBe(false));
    expect(result.current.offerScan).toBe(false);
  });

  it("surfaces a failed load, and loads again on retry", async () => {
    const { repository, result } = await loaded(golfer, (repo) => {
      repo.loadError = new Error("Analytics failed to load.");
    });

    expect(result.current.analytics).toBeNull();
    expect(result.current.loadError).toBe("Analytics failed to load.");

    repository.loadError = null;
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.analytics?.roundCount).toBe(24));
  });

  it("switches the score trend between gross and net", async () => {
    const { result } = await loaded();

    expect(result.current.scoreReading).toBe("gross");
    act(() => result.current.setScoreReading("net"));
    expect(result.current.scoreReading).toBe("net");
  });

  it("keeps each trend's rounds slider across tabs, and shows every round again on new filters", async () => {
    const { result } = await loaded();

    expect(result.current.trendShown).toEqual({ score: null, greens: null, putts: null });
    act(() => result.current.setTrendShown("greens", 8));
    act(() => result.current.setTab("putting"));
    act(() => result.current.setTab("ball-striking"));
    expect(result.current.trendShown.greens).toBe(8);

    act(() => result.current.setLimit(20));
    expect(result.current.trendShown.greens).toBeNull();
  });

  it("draws the score alone on the trend until other lines are turned on, and can turn it off", async () => {
    const { result } = await loaded();

    expect(result.current.trendLines).toEqual(["score"]);
    act(() => result.current.setTrendLines(["birdie", "double"]));
    expect(result.current.trendLines).toEqual(["birdie", "double"]);
  });

  it("opens Approach on par 4s and keeps the par type picked", async () => {
    const { result } = await loaded();

    expect(result.current.approachPar).toBe(4);
    act(() => result.current.setApproachPar(3));
    expect(result.current.approachPar).toBe(3);
  });

  it("fetches round counts ahead once each, leaving out the one on screen", async () => {
    const { repository, result } = await loaded();
    const limits = [DEFAULT_FILTERS.limit, 10];

    act(() => result.current.fetchLimitsAhead(limits));
    act(() => result.current.fetchLimitsAhead(limits));

    await waitFor(() => expect(repository.requests).toEqual([DEFAULT_FILTERS, { ...DEFAULT_FILTERS, limit: 10 }]));
  });

  it("fetches no round counts ahead at one course", async () => {
    const { repository, result } = await loaded();
    act(() => result.current.setCourse(LINKS.id));
    await waitFor(() => expect(result.current.analytics?.roundCount).toBe(4));

    act(() => result.current.fetchLimitsAhead([10, 20]));

    expect(repository.requests).toHaveLength(2);
  });
});
