import { queryOptions, useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { analyticsRepository, type AnalyticsRepository } from "./analyticsRepository";

export function playedCoursesQuery(userId: string, repository: AnalyticsRepository = analyticsRepository) {
  return queryOptions({
    queryKey: queryKeys.playedCourses(userId),
    queryFn: () => repository.getPlayedCourses(userId),
  });
}

export function usePlayedCourses(userId: string, repository: AnalyticsRepository = analyticsRepository) {
  return useQuery(playedCoursesQuery(userId, repository));
}
