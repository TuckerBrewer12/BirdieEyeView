import { renderHook, waitFor, act } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import { storedRounds } from "@/testing/fixtures/rounds";
import { pebbleBeach, pebbleBeachSummary } from "@/testing/fixtures/courses";
import {
  FakeRoundsRepository,
  type FakeRoundsRepositorySeed,
} from "@/testing/fakes/FakeRoundsRepository";
import { queryWrapper } from "@/testing/queryWrapper";
import { useLinkCoursePanelViewModel } from "../components/useLinkCoursePanelViewModel";

function renderVm(seed: FakeRoundsRepositorySeed = { rounds: storedRounds, courses: [pebbleBeach] }) {
  const repository = new FakeRoundsRepository(seed);
  const linked: string[] = [];
  const view = renderHook(
    () => useLinkCoursePanelViewModel("user-1", "round-4", () => linked.push("round-4"), repository),
    { wrapper: queryWrapper() },
  );
  return { ...view, repository, linked };
}

describe("useLinkCoursePanelViewModel", () => {
  it("finds saved courses as the golfer types", async () => {
    const { result } = renderVm();
    act(() => result.current.setQuery("Pebble"));
    await waitFor(() => expect(result.current.results.map((c) => c.name)).toEqual(["Pebble Beach"]));
  });

  it("picking a course links the round and tells the page", async () => {
    const { result, repository, linked } = renderVm();
    act(() => result.current.selectCourse(pebbleBeachSummary));

    await waitFor(() => expect(linked).toEqual(["round-4"]));
    expect(repository.store.getRound("round-4").course?.name).toBe("Pebble Beach");
    expect(result.current.error).toBeNull();
  });

  it("a failed link shows why and does not tell the page", async () => {
    const { result, linked } = renderVm({ rounds: storedRounds, linkError: "nope" });
    act(() => result.current.selectCourse(pebbleBeachSummary));

    await waitFor(() => expect(result.current.error).toBe("nope"));
    expect(result.current.linking).toBe(false);
    expect(linked).toEqual([]);
  });
});
