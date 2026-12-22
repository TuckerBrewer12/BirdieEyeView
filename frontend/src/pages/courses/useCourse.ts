import { useQuery } from "@tanstack/react-query";
import { courseQuery } from "./coursesQueries";
import { coursesRepository, type CoursesRepository } from "./coursesRepository";

export function useCourse(courseId: string | undefined, repository: CoursesRepository = coursesRepository) {
  return useQuery(courseQuery(courseId, repository));
}
