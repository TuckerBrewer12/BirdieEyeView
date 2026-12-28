import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { matchingCourses } from "@/pages/courses/coursesModel";
import { coursesQuery } from "@/pages/courses/coursesQueries";
import {
  roundsRepository,
  type CourseSearchRepository,
} from "@/pages/rounds/roundsRepository";
import type { CourseSummary } from "@/domain/course";

const MIN_QUERY_LENGTH = 2;
const DEBOUNCE_MS = 300;
const MOST_RESULTS = 20;

function mergeCourses(first: readonly CourseSummary[], then: readonly CourseSummary[]): CourseSummary[] {
  const shown = new Set(first.map((course) => course.id));
  return [...first, ...then.filter((course) => !shown.has(course.id))].slice(0, MOST_RESULTS);
}

export interface CourseSearch {
  query: string;
  setQuery: (query: string) => void;
  results: CourseSummary[];
  searching: boolean;
  reset: () => void;
}

export function useCourseSearch(
  userId?: string,
  repository: CourseSearchRepository = roundsRepository,
): CourseSearch {
  const queryClient = useQueryClient();
  const [query, setQueryState] = useState("");
  const [results, setResults] = useState<CourseSummary[]>([]);
  const [searching, setSearching] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const latestRequest = useRef(0);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
    latestRequest.current += 1;
  }, []);

  const setQuery = useCallback((q: string) => {
    setQueryState(q);
    if (timer.current) clearTimeout(timer.current);
    if (q.trim().length < MIN_QUERY_LENGTH) {
      latestRequest.current += 1;
      setResults([]);
      setSearching(false);
      return;
    }
    const loaded = matchingCourses(
      queryClient.getQueryData(coursesQuery(userId ?? "", "").queryKey) ?? [],
      q.trim(),
    );
    setResults((shown) => {
      const matches = mergeCourses(loaded, matchingCourses(shown, q.trim()));
      return matches.length > 0 ? matches : shown;
    });
    const search = async () => {
      const request = (latestRequest.current += 1);
      const isCurrent = () => request === latestRequest.current;
      setSearching(true);
      try {
        const found = await repository.searchCourses(q.trim(), userId);
        if (isCurrent()) setResults(mergeCourses(loaded, found));
      } catch {
        if (isCurrent()) setResults(loaded);
      } finally {
        if (isCurrent()) setSearching(false);
      }
    };
    timer.current = setTimeout(() => void search(), DEBOUNCE_MS);
  }, [userId, repository, queryClient]);

  const reset = useCallback(() => {
    if (timer.current) clearTimeout(timer.current);
    latestRequest.current += 1;
    setQueryState("");
    setResults([]);
    setSearching(false);
  }, []);

  return { query, setQuery, results, searching, reset };
}
