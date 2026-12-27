import { hashKey, type Query, type QueryClient, type QueryKey } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";

function fromRounds(userId: string): QueryKey[] {
  return [
    queryKeys.rounds(userId),
    queryKeys.allRounds(),
    queryKeys.allRoundComparisons(userId),
    queryKeys.dashboard(userId),
    queryKeys.analytics(userId),
    queryKeys.goalReport(userId),
    queryKeys.playedCourses(userId),
    queryKeys.allCourseLists(userId),
    queryKeys.allCourseAnalytics(userId),
    queryKeys.allCourses(),
  ];
}

function fromUser(userId: string): QueryKey[] {
  return [
    queryKeys.settings(userId),
    queryKeys.allRounds(),
    queryKeys.allCourses(),
    queryKeys.dashboard(userId),
    queryKeys.goalReport(userId),
    queryKeys.analytics(userId),
  ];
}

async function markStale(queryClient: QueryClient, keys: QueryKey[], written: QueryKey[] = []): Promise<void> {
  const fresh = new Set(written.map(hashKey));
  const predicate = (query: Query) => !fresh.has(query.queryHash);
  await Promise.all(keys.map((queryKey) => queryClient.cancelQueries({ queryKey, predicate, type: "inactive" })));
  await Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey, predicate })));
}

export function roundsChanged(queryClient: QueryClient, userId: string, written: QueryKey[] = []): Promise<void> {
  return markStale(queryClient, fromRounds(userId), written);
}

export function userChanged(queryClient: QueryClient, userId: string): Promise<void> {
  return markStale(queryClient, fromUser(userId));
}

const NOT_THE_GOLFERS: ReadonlySet<unknown> = new Set([
  queryKeys.emailVerification("")[0],
  queryKeys.scanText(null)[0],
  queryKeys.scanReport(null)[0],
]);

export function forgetOtherGolfers(queryClient: QueryClient, userId: string | null): void {
  queryClient.removeQueries({
    type: "inactive",
    predicate: ({ queryKey }) => !NOT_THE_GOLFERS.has(queryKey[0]) && !queryKey.includes(userId),
  });
}
