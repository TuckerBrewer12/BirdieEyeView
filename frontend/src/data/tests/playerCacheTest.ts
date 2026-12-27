import { QueryClient, QueryObserver, type QueryKey } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { forgetOtherGolfers, roundsChanged, userChanged } from "../playerCache";
import { queryKeys } from "../queryKeys";

function cacheWith(keys: QueryKey[]) {
  const client = new QueryClient();
  for (const key of keys) client.setQueryData(key, {});
  return client;
}

function stale(client: QueryClient, keys: QueryKey[]) {
  return keys.filter((key) => client.getQueryState(key)?.isInvalidated);
}

const fromRounds = [
  queryKeys.rounds("user-1"),
  queryKeys.round("round-1"),
  queryKeys.roundComparison("user-1", "round-2"),
  queryKeys.dashboard("user-1"),
  queryKeys.analytics("user-1", { limit: 20 }),
  queryKeys.benchmarkComparison("user-1", { against: "handicap" }),
  queryKeys.goalReport("user-1", 89),
  queryKeys.playedCourses("user-1"),
  queryKeys.courses("user-1", "pebble"),
  queryKeys.courseAnalytics("user-1", "course-1"),
  queryKeys.course("course-1"),
];

const unrelated = [
  queryKeys.user("user-1"),
  queryKeys.friendships("user-1"),
  queryKeys.dashboard("user-2"),
  queryKeys.rounds("user-2"),
];

describe("playerCache", () => {
  it("marks every figure a round feeds stale when the golfer's rounds change", async () => {
    const client = cacheWith([...fromRounds, ...unrelated]);

    await roundsChanged(client, "user-1");

    expect(stale(client, fromRounds)).toEqual(fromRounds);
    expect(stale(client, unrelated)).toEqual([]);
  });

  it("marks the figures that start from the profile stale when the golfer changes", async () => {
    const fromUser = [
      queryKeys.settings("user-1"),
      queryKeys.round("round-1"),
      queryKeys.course("course-1"),
      queryKeys.dashboard("user-1"),
      queryKeys.goalReport("user-1", 89),
      queryKeys.analytics("user-1", { limit: 20 }),
    ];
    const client = cacheWith([...fromUser, ...unrelated]);

    await userChanged(client, "user-1");

    expect(stale(client, fromUser)).toEqual(fromUser);
    expect(stale(client, unrelated)).toEqual([]);
  });

  it("keeps an entry the change just wrote fresh", async () => {
    const client = cacheWith([queryKeys.round("round-1"), queryKeys.round("round-2")]);

    await roundsChanged(client, "user-1", [queryKeys.round("round-1")]);

    expect(stale(client, [queryKeys.round("round-1"), queryKeys.round("round-2")])).toEqual([
      queryKeys.round("round-2"),
    ]);
  });

  it("drops an answer asked for before the change", async () => {
    const dashboard = queryKeys.dashboard("user-1");
    const client = cacheWith([dashboard]);
    let answer: (score: number) => void = () => undefined;
    const early = client.prefetchQuery({
      queryKey: dashboard,
      queryFn: () => new Promise<number>((resolve) => (answer = resolve)),
    });

    await roundsChanged(client, "user-1");
    answer(80);
    await early;

    expect(client.getQueryData(dashboard)).toEqual({});
    expect(stale(client, [dashboard])).toEqual([dashboard]);
  });

  it("forgets everything of the golfer who left, and keeps the reading of a card", () => {
    const kept = [queryKeys.scanText("photo-1"), queryKeys.scanReport("retry-1"), queryKeys.emailVerification("token")];
    const client = cacheWith([...fromRounds, ...unrelated, ...kept]);

    forgetOtherGolfers(client, null);

    expect(client.getQueryCache().getAll().map(({ queryKey }) => queryKey)).toEqual(kept);
  });

  it("keeps what is already loaded for the golfer who takes over", () => {
    const client = cacheWith([queryKeys.rounds("user-1"), queryKeys.round("round-1"), queryKeys.rounds("user-2")]);

    forgetOtherGolfers(client, "user-2");

    expect(client.getQueryCache().getAll().map(({ queryKey }) => queryKey)).toEqual([queryKeys.rounds("user-2")]);
  });

  it("settles even when a mounted query's refetch fails", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(queryKeys.analytics("user-1", { limit: 20 }), {});
    const observer = new QueryObserver(client, {
      queryKey: queryKeys.analytics("user-1", { limit: 20 }),
      queryFn: () => Promise.reject(new Error("Server error")),
      staleTime: Infinity,
    });
    const unsubscribe = observer.subscribe(() => undefined);

    await expect(userChanged(client, "user-1")).resolves.toBeUndefined();
    expect(client.getQueryState(queryKeys.analytics("user-1", { limit: 20 }))?.status).toBe("error");
    unsubscribe();
  });
});
