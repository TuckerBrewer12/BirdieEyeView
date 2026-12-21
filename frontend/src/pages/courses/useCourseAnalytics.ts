import { useQuery } from "@tanstack/react-query";
import { courseAnalyticsQuery } from "./coursesQueries";
import { coursesRepository, type CoursesRepository } from "./coursesRepository";

export function useCourseAnalytics(
  userId: string,
  courseId: string | undefined,
  repository: CoursesRepository = coursesRepository,
) {
  return useQuery(courseAnalyticsQuery(userId, courseId, repository));
}
