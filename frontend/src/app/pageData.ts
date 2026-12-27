import type { QueryClient } from "@tanstack/react-query";
import { matchPath, type Params } from "react-router-dom";
import { queryKeys } from "@/data/queryKeys";
import type { RoundSummary } from "@/domain";
import { analyticsQuery } from "@/data/useAnalytics";
import { friendshipsQuery } from "@/data/useFriendships";
import { goalReportQuery } from "@/data/useGoalReport";
import { userQuery } from "@/data/useUser";
import { DEFAULT_FILTERS } from "@/pages/analytics/model";
import { PROFILE_FILTERS } from "@/pages/analytics/profileModel";
import { benchmarkComparisonQuery } from "@/pages/analytics/useBenchmarkComparison";
import { playedCoursesQuery } from "@/pages/analytics/usePlayedCourses";
import { CAREER_FILTERS } from "@/pages/career/model";
import { courseAnalyticsQuery, courseQuery, coursesQuery } from "@/pages/courses/coursesQueries";
import { dashboardQuery } from "@/pages/dashboard/dashboardQuery";
import { ALL_COURSES, filterRounds } from "@/pages/rounds/roundsModel";
import { roundComparisonQuery, roundQuery, roundsQuery } from "@/pages/rounds/roundsQueries";
import { settingsQuery } from "@/pages/settings/useSettings";

type Prefetch = (client: QueryClient, userId: string, params: Params) => Array<Promise<void>>;

async function prefetchProfile(client: QueryClient, userId: string): Promise<void> {
  const lastRounds = analyticsQuery(userId, PROFILE_FILTERS);
  await client.prefetchQuery(lastRounds);
  const handicap = client.getQueryData(lastRounds.queryKey)?.next_level_handicap;
  if (handicap != null) await client.prefetchQuery(benchmarkComparisonQuery(userId, { against: "handicap", handicap }));
}

async function prefetchUserAndGoal(client: QueryClient, userId: string): Promise<void> {
  const golfer = userQuery(userId);
  await client.prefetchQuery(golfer);
  const goal = client.getQueryData(golfer.queryKey)?.scoring_goal;
  if (goal != null) await client.prefetchQuery(goalReportQuery(userId, goal));
}

const PAGE_DATA: Array<[path: string, prefetch: Prefetch]> = [
  ["/", (client, userId) => [client.prefetchQuery(dashboardQuery(userId)), prefetchUserAndGoal(client, userId)]],
  ["/rounds", (client, userId) => [client.prefetchQuery(roundsQuery(userId))]],
  [
    "/rounds/:roundId",
    (client, userId, { roundId }) =>
      roundId
        ? [client.prefetchQuery(roundQuery(roundId)), client.prefetchQuery(roundComparisonQuery(userId, roundId))]
        : [],
  ],
  ["/courses", (client, userId) => [client.prefetchQuery(coursesQuery(userId, ""))]],
  [
    "/courses/:courseId",
    (client, userId, { courseId }) => [
      client.prefetchQuery(courseQuery(courseId)),
      client.prefetchQuery(courseAnalyticsQuery(userId, courseId)),
    ],
  ],
  [
    "/analytics",
    (client, userId) => [
      client.prefetchQuery(analyticsQuery(userId, DEFAULT_FILTERS)),
      client.prefetchQuery(playedCoursesQuery(userId)),
      client.prefetchQuery(userQuery(userId)),
      client.prefetchQuery(friendshipsQuery(userId)),
      prefetchProfile(client, userId),
    ],
  ],
  ["/career", (client, userId) => [client.prefetchQuery(analyticsQuery(userId, CAREER_FILTERS))]],
  ["/settings", (client, userId) => [client.prefetchQuery(settingsQuery(userId))]],
];

export function prefetchPageData(client: QueryClient, userId: string, pathname: string): Promise<unknown> {
  for (const [path, prefetch] of PAGE_DATA) {
    const match = matchPath(path, pathname);
    if (match) return Promise.all(prefetch(client, userId, match.params));
  }
  return Promise.resolve();
}

const ROUNDS_FETCHED_AHEAD = 5;
const COMPARISONS_FETCHED_AHEAD = 3;
const COURSES_FETCHED_AHEAD = 3;

function newestRounds(client: QueryClient, userId: string): RoundSummary[] {
  const rounds = client.getQueryData<RoundSummary[]>(queryKeys.rounds(userId)) ?? [];
  return filterRounds(rounds, { scope: "all", course: ALL_COURSES, search: "", sort: "newest" });
}

export async function prefetchLatestRounds(client: QueryClient, userId: string): Promise<void> {
  const latest = newestRounds(client, userId).slice(0, ROUNDS_FETCHED_AHEAD);
  await Promise.all(latest.map((round) => client.prefetchQuery(roundQuery(round.id))));
  for (const { id } of latest.slice(0, COMPARISONS_FETCHED_AHEAD)) {
    if (client.getQueryData(queryKeys.roundComparison(userId, id)) === undefined) {
      await client.prefetchQuery(roundComparisonQuery(userId, id));
    }
  }
}

export async function prefetchLastPlayedCourses(client: QueryClient, userId: string): Promise<void> {
  const played = new Set(newestRounds(client, userId).flatMap(({ course }) => course?.id ?? []));
  for (const courseId of [...played].slice(0, COURSES_FETCHED_AHEAD)) {
    if (client.getQueryData(queryKeys.courseAnalytics(userId, courseId)) === undefined) {
      await prefetchPageData(client, userId, `/courses/${courseId}`);
    }
  }
}
