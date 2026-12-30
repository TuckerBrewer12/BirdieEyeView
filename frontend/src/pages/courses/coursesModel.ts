import type { CourseSummary } from "@/domain/course";
import { byValue } from "../rounds/roundsModel";

export type CourseSort = "last-played" | "most-played" | "name";

export interface CourseSortOption {
  value: CourseSort;
  label: string;
}

export const COURSE_SORT_LABELS: Record<CourseSort, string> = {
  "last-played": "Last played",
  "most-played": "Most played",
  name: "A–Z",
};

export const COURSE_SORT_OPTIONS: readonly CourseSortOption[] = (Object.keys(COURSE_SORT_LABELS) as CourseSort[]).map(
  (value) => ({ value, label: COURSE_SORT_LABELS[value] }),
);

const SORTS: Record<CourseSort, { value: (course: CourseSummary) => string | number | null; ascending: boolean }> = {
  "last-played": { value: (course) => course.record?.lastPlayed ?? null, ascending: false },
  "most-played": { value: (course) => course.record?.roundsPlayed ?? null, ascending: false },
  name: { value: (course) => course.name?.toLowerCase() ?? null, ascending: true },
};

export function sortCourses(courses: readonly CourseSummary[], sort: CourseSort): CourseSummary[] {
  const { value, ascending } = SORTS[sort];
  return [...courses].sort(byValue(value, ascending));
}

export function matchingCourses(courses: readonly CourseSummary[], query: string): CourseSummary[] {
  const needle = query.toLowerCase();
  return courses.filter(({ name, location }) =>
    [name, location].some((text) => text?.toLowerCase().includes(needle)),
  );
}

export function withLoadedMatches(
  answer: readonly CourseSummary[],
  loaded: readonly CourseSummary[],
  query: string,
): CourseSummary[] {
  const answered = new Set(answer.map((course) => course.id));
  return [...answer, ...matchingCourses(loaded, query).filter((course) => !answered.has(course.id))];
}
