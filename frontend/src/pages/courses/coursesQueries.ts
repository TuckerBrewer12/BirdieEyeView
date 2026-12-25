import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { coursesRepository, type CoursesRepository } from "./coursesRepository";

export function coursesQuery(userId: string, search: string, repository: CoursesRepository = coursesRepository) {
  return queryOptions({
    queryKey: queryKeys.courses(userId, search),
    queryFn: () => (search ? repository.searchCourseList(search, userId) : repository.getCourses(userId)),
  });
}

export function courseQuery(
  courseId: string | undefined,
  repository: Pick<CoursesRepository, "getCourse"> = coursesRepository,
) {
  return queryOptions({
    queryKey: queryKeys.course(courseId),
    queryFn: () => repository.getCourse(courseId!),
    enabled: !!courseId,
  });
}

export function courseAnalyticsQuery(
  userId: string,
  courseId: string | undefined,
  repository: CoursesRepository = coursesRepository,
) {
  return queryOptions({
    queryKey: queryKeys.courseAnalytics(userId, courseId),
    queryFn: () => repository.getCourseAnalytics(userId, courseId!),
    enabled: !!courseId,
  });
}
