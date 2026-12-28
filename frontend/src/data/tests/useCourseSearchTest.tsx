import type { ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, act } from "@testing-library/react";
import { describe, it, expect, beforeEach, afterEach, vi } from "vitest";
import { courseSummaryFrom, type CourseSummary } from "@/domain/course";
import { coursesQuery } from "@/pages/courses/coursesQueries";
import { pebbleBeachSummary, searchableCourses } from "@/testing/fixtures/courses";
import {
  FakeRoundsRepository,
  type FakeRoundsRepositorySeed,
} from "@/testing/fakes/FakeRoundsRepository";
import { useCourseSearch } from "../useCourseSearch";

const DEBOUNCE_MS = 300;

function namedCourse(name: string): CourseSummary {
  return { ...pebbleBeachSummary, id: name, name, location: null };
}

function renderSearch(
  seed: FakeRoundsRepositorySeed = { courses: searchableCourses },
  loaded?: CourseSummary[],
) {
  const repository = new FakeRoundsRepository(seed);
  const client = new QueryClient();
  if (loaded) client.setQueryData(coursesQuery("user-1", "").queryKey, loaded);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const rendered = renderHook(() => useCourseSearch("user-1", repository), { wrapper });
  return { repository, ...rendered };
}

async function advancePastDebounce(ms = DEBOUNCE_MS) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

describe("useCourseSearch", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("never searches for a query under two characters", async () => {
    const { result, repository } = renderSearch();
    act(() => result.current.setQuery("p"));
    await advancePastDebounce();

    expect(repository.searchedQueries).toEqual([]);
    expect(result.current.results).toEqual([]);
    expect(result.current.query).toBe("p");
  });

  it("clears earlier results when the query drops below two characters", async () => {
    const { result } = renderSearch();
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();
    expect(result.current.results).toHaveLength(1);

    act(() => result.current.setQuery("p"));
    expect(result.current.results).toEqual([]);
  });

  it("dropping below two characters cancels an in-flight search and stops the spinner", async () => {
    const { result } = renderSearch({ courses: searchableCourses, searchDelaysMs: [500] });
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();
    expect(result.current.searching).toBe(true);

    act(() => result.current.setQuery("p"));
    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);

    await advancePastDebounce(500);
    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);
  });

  it("waits the full debounce before searching", async () => {
    const { result, repository } = renderSearch();
    act(() => result.current.setQuery("pebble"));

    await advancePastDebounce(DEBOUNCE_MS - 1);
    expect(repository.searchedQueries).toEqual([]);

    await advancePastDebounce(1);
    expect(repository.searchedQueries).toEqual(["pebble"]);
  });

  it("debounces fast typing into one search for the final query", async () => {
    const { result, repository } = renderSearch();
    act(() => result.current.setQuery("pe"));
    await advancePastDebounce(100);
    act(() => result.current.setQuery("peb"));
    await advancePastDebounce(100);
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    expect(repository.searchedQueries).toEqual(["pebble"]);
  });

  it("lands results and stops searching", async () => {
    const { result } = renderSearch();
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    expect(result.current.results).toEqual([pebbleBeachSummary]);
    expect(result.current.searching).toBe(false);
  });

  it("does not show a spinner until the debounce elapses", async () => {
    const { result } = renderSearch({ courses: searchableCourses, searchDelaysMs: [50] });
    act(() => result.current.setQuery("pebble"));

    await advancePastDebounce(DEBOUNCE_MS - 1);
    expect(result.current.searching).toBe(false);

    await advancePastDebounce(1);
    expect(result.current.searching).toBe(true);

    await advancePastDebounce(50);
    expect(result.current.searching).toBe(false);
  });

  it("trims the query before searching", async () => {
    const { result, repository } = renderSearch();
    act(() => result.current.setQuery("  pebble  "));
    await advancePastDebounce();

    expect(repository.searchedQueries).toEqual(["pebble"]);
    expect(result.current.results).toEqual([pebbleBeachSummary]);
  });

  it("a failed search leaves results empty and stops searching", async () => {
    const { result } = renderSearch({ courses: searchableCourses, searchError: "offline" });
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);
  });

  it("a slow earlier search cannot overwrite a newer one", async () => {
    const { result, repository } = renderSearch({
      courses: searchableCourses,
      searchDelaysMs: [500, 10],
    });

    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();
    expect(repository.searchedQueries).toEqual(["pebble"]);

    act(() => result.current.setQuery("zzzz"));
    await advancePastDebounce();
    await advancePastDebounce(10);

    expect(repository.searchedQueries).toEqual(["pebble", "zzzz"]);
    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);

    await advancePastDebounce(500);
    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);
  });

  it("reset clears the query, results and spinner", async () => {
    const { result } = renderSearch();
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();
    expect(result.current.results).toHaveLength(1);

    act(() => result.current.reset());
    expect(result.current.query).toBe("");
    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);
  });

  it("reset cancels a search that has not fired yet", async () => {
    const { result, repository } = renderSearch();
    act(() => result.current.setQuery("pebble"));
    act(() => result.current.reset());
    await advancePastDebounce();

    expect(repository.searchedQueries).toEqual([]);
    expect(result.current.results).toEqual([]);
  });

  it("reset discards a search that is already in flight", async () => {
    const { result } = renderSearch({ courses: searchableCourses, searchDelaysMs: [500] });
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();
    expect(result.current.searching).toBe(true);

    act(() => result.current.reset());
    await advancePastDebounce(500);

    expect(result.current.results).toEqual([]);
    expect(result.current.searching).toBe(false);
  });

  it("unmounting cancels a search that has not fired yet", async () => {
    const { result, repository, unmount } = renderSearch();
    act(() => result.current.setQuery("pebble"));
    unmount();
    await advancePastDebounce();

    expect(repository.searchedQueries).toEqual([]);
  });

  const names = (courses: CourseSummary[]) => courses.map((course) => course.name);

  it("shows matching loaded courses at once, then adds the server's below them", async () => {
    const { result } = renderSearch(
      { courses: searchableCourses.map((course) => ({ ...course, name: "Pebble Creek", id: "creek" })) },
      [namedCourse("Old Pebble"), namedCourse("Torrey Pines")],
    );

    act(() => result.current.setQuery("pebble"));
    expect(names(result.current.results)).toEqual(["Old Pebble"]);

    await advancePastDebounce();
    expect(names(result.current.results)).toEqual(["Old Pebble", "Pebble Creek"]);
  });

  it("keeps the server's matches up while more is typed, without the ones that no longer match", async () => {
    const [course] = searchableCourses;
    const { result } = renderSearch({
      courses: [
        { ...course, id: "creek", name: "Pebble Creek", location: null },
        { ...course, id: "hills", name: "Pebble Hills", location: null },
      ],
    });
    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    act(() => result.current.setQuery("pebble h"));

    expect(names(result.current.results)).toEqual(["Pebble Hills"]);
  });

  it("shows a course once when the server finds it too, and at most twenty", async () => {
    const loaded = [courseSummaryFrom(searchableCourses[0])];
    const { result } = renderSearch(undefined, [
      ...loaded,
      ...Array.from({ length: 40 }, (_, i) => namedCourse(`Pebble ${i}`)),
    ]);

    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    expect(result.current.results).toHaveLength(20);
    expect(names(result.current.results).filter((name) => name === loaded[0].name)).toHaveLength(1);
  });

  it("keeps loaded matches when the search fails", async () => {
    const { result } = renderSearch({ courses: searchableCourses, searchError: "offline" }, [namedCourse("Old Pebble")]);

    act(() => result.current.setQuery("pebble"));
    await advancePastDebounce();

    expect(names(result.current.results)).toEqual(["Old Pebble"]);
    expect(result.current.searching).toBe(false);
  });
});
