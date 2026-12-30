import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import type { ReactNode } from "react";
import { populatedCourses } from "@/testing/fixtures/courses";
import { FakeCoursesRepository } from "@/testing/fakes/FakeCoursesRepository";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { recordRounds, storedRounds } from "@/testing/fixtures/rounds";
import { useCoursesPageViewModel } from "../useCoursesPageViewModel";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function keptData() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return { client, wrapper };
}

function renderVm(
  repository: FakeCoursesRepository,
  rounds: FakeRoundsRepository = new FakeRoundsRepository({ rounds: storedRounds }),
) {
  return renderHook(() => useCoursesPageViewModel("user-1", repository, rounds), { wrapper });
}

function names(courses: { name: string | null }[]) {
  return courses.map((course) => course.name);
}

class ReadCourses extends FakeCoursesRepository {
  readonly read: string[] = [];

  override async getCourse(courseId: string) {
    this.read.push(`course ${courseId}`);
    return super.getCourse(courseId);
  }

  override async getCourseAnalytics(userId: string, courseId: string) {
    this.read.push(`record ${courseId}`);
    return super.getCourseAnalytics(userId, courseId);
  }
}

describe("useCoursesPageViewModel", () => {
  it("does not fetch a course ahead again after a change marks it out of date", async () => {
    const [one, two] = ["course-1", "course-2"];
    const repository = new ReadCourses([one, two].map((id) => ({ ...populatedCourses[0], id })));
    const rounds = new FakeRoundsRepository({ rounds: storedRounds });
    const { client, wrapper } = keptData();
    const visit = () => renderHook(() => useCoursesPageViewModel("user-1", repository, rounds), { wrapper });
    const first = visit();
    act(() => first.result.current.fetchAhead(one));
    await waitFor(() => expect(client.isFetching()).toBe(0));
    first.unmount();
    await client.invalidateQueries();

    const second = visit();
    act(() => [one, two].forEach((id) => second.result.current.fetchAhead(id)));

    await waitFor(() =>
      expect(repository.read).toEqual([one, two].flatMap((id) => [`course ${id}`, `record ${id}`])),
    );
  });

  it("fetches each course and the golfer's record there ahead once, for at most 15 courses", async () => {
    const ids = Array.from({ length: 17 }, (_, i) => `course-${i}`);
    const repository = new ReadCourses(ids.map((id) => ({ ...populatedCourses[0], id })));
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => [ids[0], ...ids].forEach((id) => result.current.fetchAhead(id)));

    await waitFor(() =>
      expect(repository.read).toEqual(ids.slice(0, 15).flatMap((id) => [`course ${id}`, `record ${id}`])),
    );
  });

  it("debounces search before calling searchCourses", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(repository.getCoursesCalls).toEqual(["user-1"]);
    expect(repository.searchQueries).toEqual([]);

    act(() => result.current.setSearch("blue"));
    expect(repository.searchQueries).toEqual([]);

    await waitFor(() => expect(repository.searchQueries).toEqual(["blue"]));
    expect(result.current.visibleCourses.map((course) => course.name)).toEqual(["Blue Rock"]);
  });

  it("empty search loads the full course list", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setSearch("blue"));
    await waitFor(() => expect(repository.searchQueries).toEqual(["blue"]));

    act(() => result.current.setSearch(""));
    await waitFor(() => expect(repository.getCoursesCalls).toEqual(["user-1", "user-1"]));
    expect(result.current.visibleCourses).toHaveLength(3);
  });

  it("surfaces a load error for the view", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    repository.error = new Error("Could not load courses.");
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.error).toBe("Could not load courses."));
  });

  it("does not show the empty copy when a load error is showing", async () => {
    const repository = new FakeCoursesRepository([]);
    repository.error = new Error("Could not load courses.");
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.error).toBe("Could not load courses."));
    expect(result.current.showEmpty).toBe(false);
    expect(result.current.visibleCourses).toEqual([]);
  });

  it("shows the empty copy only for a successful empty list", async () => {
    const { result } = renderVm(new FakeCoursesRepository([]));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.error).toBeNull();
    expect(result.current.showEmpty).toBe(true);
  });

  it("opens sorted A to Z until the course list sends a last played day", async () => {
    const { result } = renderVm(new FakeCoursesRepository(populatedCourses));
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.sortLabel).toBe("A–Z");
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock", "Half Moon Bay", "Pebble Beach"]);
  });

  it("puts the course played most recently first under Last played once the list sends the day", async () => {
    const days = ["2026-04-18", "2026-06-15", null];
    const listed = populatedCourses.map((course, i) => ({ ...course, last_played: days[i] }));
    const { result } = renderVm(new FakeCoursesRepository(listed));
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.selectSort("last-played"));
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock", "Half Moon Bay", "Pebble Beach"]);
  });

  it("sorts by most played and by name", async () => {
    const { result } = renderVm(new FakeCoursesRepository(populatedCourses));
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.selectSort("most-played"));
    expect(names(result.current.visibleCourses)).toEqual(["Half Moon Bay", "Blue Rock", "Pebble Beach"]);
    act(() => result.current.selectSort("name"));
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock", "Half Moon Bay", "Pebble Beach"]);
  });

  it("gives the Most played badge to the course with the most saved rounds", async () => {
    const { result } = renderVm(
      new FakeCoursesRepository(populatedCourses),
      new FakeRoundsRepository({ rounds: recordRounds }),
    );
    await waitFor(() => expect(result.current.recordsFor("course-hmb")).toEqual([{ kind: "most-played", value: 2 }]));
    expect(result.current.recordsFor("course-blue-rock")).toEqual([]);
  });

  it("shows the loaded courses that match as soon as the golfer types", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setSearch("BLUE "));
    expect(repository.searchQueries).toEqual([]);
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock"]);
    expect(result.current.loading).toBe(false);
    expect(result.current.searching).toBe(true);

    await waitFor(() => expect(result.current.searching).toBe(false));
    expect(repository.searchQueries).toEqual(["BLUE"]);
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock"]);
  });

  it("keeps loading until the server answers when no loaded course matches", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    repository.unlistedCourses = [{ ...populatedCourses[0], id: "course-augusta", name: "Augusta National" }];
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setSearch("augusta"));
    expect(result.current.visibleCourses).toEqual([]);
    expect(result.current.loading).toBe(true);
    expect(result.current.showEmpty).toBe(false);

    await waitFor(() => expect(names(result.current.visibleCourses)).toEqual(["Augusta National"]));
  });

  it("keeps the loaded matches that the server's answer had no room for", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    repository.searchLimit = 1;
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setSearch("b"));
    const matches = ["Blue Rock", "Half Moon Bay", "Pebble Beach"];
    expect(names(result.current.visibleCourses)).toEqual(matches);
    await waitFor(() => expect(result.current.searching).toBe(false));
    expect(names(result.current.visibleCourses)).toEqual(matches);
  });

  it("keeps the loaded matches when the search fails, and says it failed", async () => {
    const repository = new FakeCoursesRepository(populatedCourses);
    repository.searchError = new Error("Could not load courses.");
    const { result } = renderVm(repository);
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setSearch("blue"));
    await waitFor(() => expect(result.current.error).toBe("Could not load courses."));
    expect(names(result.current.visibleCourses)).toEqual(["Blue Rock"]);
    expect(result.current.searching).toBe(false);
  });

  it("gives no Most played badge before ten rounds", async () => {
    const rounds = new FakeRoundsRepository({ rounds: storedRounds });
    const { result } = renderVm(new FakeCoursesRepository(populatedCourses), rounds);
    await waitFor(() => expect(result.current.loading).toBe(false));
    await act(async () => {});
    expect(result.current.recordsFor("course-hmb")).toEqual([]);
  });
});
