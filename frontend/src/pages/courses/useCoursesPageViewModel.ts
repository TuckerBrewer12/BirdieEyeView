import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { messageFrom } from "@/lib/userFacingErrors";
import type { CourseSummary } from "@/domain/course";
import { mostPlayedCourse, type RecordMark } from "@/domain/records";
import { roundsRepository, type RoundsRepository } from "../rounds/roundsRepository";
import { roundsQuery } from "../rounds/roundsQueries";
import { coursesRepository, type CoursesRepository } from "./coursesRepository";
import {
  COURSE_SORT_LABELS,
  COURSE_SORT_OPTIONS,
  sortCourses,
  type CourseSort,
  type CourseSortOption,
} from "./coursesModel";
import { courseAnalyticsQuery, courseQuery } from "./coursesQueries";
import { useCourses } from "./useCourses";


const SEARCH_DEBOUNCE_MS = 300;
const MOST_FETCHED_AHEAD = 15;
const NO_RECORDS: readonly RecordMark[] = [];

export interface CoursesPageViewModel {
  loading: boolean;
  error: string | null;
  showEmpty: boolean;
  visibleCourses: CourseSummary[];
  search: string;
  setSearch: (q: string) => void;
  sort: CourseSort;
  sortLabel: string;
  sortOptions: readonly CourseSortOption[];
  selectSort: (sort: CourseSort) => void;
  recordsFor: (courseId: string) => readonly RecordMark[];
  fetchAhead: (courseId: string) => void;
}

export function useCoursesPageViewModel(
  userId: string,
  repository: CoursesRepository = coursesRepository,
  rounds: Pick<RoundsRepository, "getRoundsForUser"> = roundsRepository,
): CoursesPageViewModel {
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sort, setSort] = useState<CourseSort>("name");

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(search), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [search]);

  const { data: courses = [], isLoading: loading, isError, error } = useCourses(
    userId,
    debouncedSearch,
    repository,
  );
  const { data: playedRounds } = useQuery(roundsQuery(userId, rounds));
  const loadError = isError ? messageFrom(error, "Could not load courses.") : null;

  const visibleCourses = useMemo(() => sortCourses(courses, sort), [courses, sort]);
  const mostPlayed = useMemo(() => mostPlayedCourse(playedRounds ?? []), [playedRounds]);
  const recordsFor = useCallback(
    (courseId: string) => (mostPlayed?.courseId === courseId ? [mostPlayed.mark] : NO_RECORDS),
    [mostPlayed],
  );

  const queryClient = useQueryClient();
  const fetchedAhead = useRef(new Set<string>());
  const fetchAhead = useCallback(
    (courseId: string) => {
      if (fetchedAhead.current.size >= MOST_FETCHED_AHEAD) return;
      fetchedAhead.current.add(courseId);
      const untilChanged = { staleTime: Infinity };
      void queryClient.prefetchQuery({ ...courseQuery(courseId, repository), ...untilChanged });
      void queryClient.prefetchQuery({ ...courseAnalyticsQuery(userId, courseId, repository), ...untilChanged });
    },
    [queryClient, userId, repository],
  );

  return {
    loading,
    error: loadError,
    showEmpty: !loading && loadError == null && visibleCourses.length === 0,
    visibleCourses,
    search,
    setSearch,
    sort,
    sortLabel: COURSE_SORT_LABELS[sort],
    sortOptions: COURSE_SORT_OPTIONS,
    selectSort: setSort,
    recordsFor,
    fetchAhead,
  };
}
