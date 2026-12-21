import { useQuery } from "@tanstack/react-query";
import { coursesQuery } from "./coursesQueries";
import { coursesRepository, type CoursesRepository } from "./coursesRepository";

export function useCourses(userId: string, search: string, repository: CoursesRepository = coursesRepository) {
  return useQuery(coursesQuery(userId, search, repository));
}
