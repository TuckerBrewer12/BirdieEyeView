import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import type { ReactNode } from "react";
import { recordRounds, storedNines, storedRounds, nRounds } from "@/testing/fixtures/rounds";
import {
  FakeRoundsRepository,
  type FakeRoundsRepositorySeed,
} from "@/testing/fakes/FakeRoundsRepository";
import { useRoundsPageViewModel } from "../useRoundsPageViewModel";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function renderVm(seed: FakeRoundsRepositorySeed = { rounds: storedRounds }) {
  const repository = new FakeRoundsRepository(seed);
  return renderHook(() => useRoundsPageViewModel("user-1", repository), { wrapper });
}

describe("useRoundsPageViewModel", () => {
  it("a failed load says so, and Retry loads the rounds", async () => {
    const repository = new FakeRoundsRepository({ rounds: storedRounds, roundsError: "Rounds are down." });
    const { result } = renderHook(() => useRoundsPageViewModel("user-1", repository), { wrapper });
    await waitFor(() => expect(result.current.loadError).toBe("Rounds are down."));
    expect(result.current.rounds).toEqual([]);

    repository.store.roundsError = null;
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.loadError).toBeNull());
    expect(result.current.rounds).toHaveLength(storedRounds.length);
  });

  it("puts the most-played course first after All courses", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.courseOptions.map((option) => option.label).slice(0, 2)).toEqual([
      "All courses",
      "Half Moon Bay",
    ]);
    expect(result.current.courseLabel).toBe("All courses");
  });

  it("Best score follows the server's order and names the sort", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.selectSort("best"));
    expect(result.current.filteredRounds.map((r) => r.score)).toEqual([69, 72, 78, 85]);
    expect(result.current.sortKey).toBe("best");
    expect(result.current.sortLabel).toBe("Best score");
  });

  it("a sort keeps the scope picked", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.pickScope("last20"));
    act(() => result.current.selectSort("oldest"));
    expect(result.current.scope).toBe("last20");
    expect(result.current.sortLabel).toBe("Oldest");
  });

  it("offers no holes switch to a golfer with no nines", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.holesOptions).toBeNull();
    expect(result.current.holes).toBe("all");
  });

  it("switches the list between all holes, 18 holes and 9 holes", async () => {
    const { result } = renderVm({ rounds: [...storedRounds, ...storedNines] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.holesOptions?.map((option) => option.label)).toEqual(["All holes", "18 holes", "9 holes"]);
    expect(result.current.filteredRounds).toHaveLength(6);

    act(() => result.current.pickHoles("9"));
    expect(result.current.holes).toBe("9");
    expect(result.current.filteredRounds.map((r) => r.id)).toEqual(["round-nine-1", "round-nine-2"]);

    act(() => result.current.pickHoles("18"));
    expect(result.current.filteredRounds.map((r) => r.format)).toEqual([18, 18, 18, 18]);
  });

  it("Best score under 9 holes orders the nines among themselves, keeping the scope", async () => {
    const { result } = renderVm({ rounds: [...storedRounds, ...storedNines] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.pickScope("last20"));
    act(() => result.current.pickHoles("9"));
    act(() => result.current.selectSort("best"));
    expect(result.current.filteredRounds.map((r) => r.score)).toEqual([38, 43]);
    expect(result.current.scope).toBe("last20");
  });

  it("tapping the pressed scope again keeps it", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.pickScope("last20"));
    act(() => result.current.pickScope(undefined));
    expect(result.current.scope).toBe("last20");
  });

  it("Last 20 keeps the 20 most recent rounds", async () => {
    const { result } = renderVm({ rounds: nRounds(25) });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.pickScope("last20"));
    expect(result.current.filteredRounds).toHaveLength(20);
    expect(result.current.filteredRounds[0]?.course?.name).toBe("Course 25");
  });

  it("a course narrows the list and names the menu", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.setCourse("Blue Rock"));
    expect(result.current.filteredRounds.map((r) => r.course?.name)).toEqual(["Blue Rock"]);
    expect(result.current.courseLabel).toBe("Blue Rock");
  });

  it("keeps the phone's search open while it holds a query", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.searchOpen).toBe(false);
    act(() => result.current.setSearch("blue"));
    expect(result.current.searchOpen).toBe(true);
  });

  it("keeps the unfiltered list available after search", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.rounds).toHaveLength(4);

    act(() => result.current.setSearch("blue"));
    expect(result.current.filteredRounds).toHaveLength(1);
    expect(result.current.rounds).toHaveLength(4);
  });

  it("toggleLink moves the panel rather than opening a second one", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.toggleLink("round-4"));
    act(() => result.current.toggleLink("round-1"));

    expect(result.current.isLinkOpen("round-4")).toBe(false);
    expect(result.current.isLinkOpen("round-1")).toBe(true);
  });

  it("words the round being linked for the sheet's title", async () => {
    const { result } = renderVm();
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.toggleLink("round-4"));
    expect(result.current.linking?.line).toMatch(/^Scanned Scorecard · \w{3} \d{1,2} · 85$/);
  });

  it("hands each round the records it holds, counted over every round whatever the filter", async () => {
    const { result } = renderVm({ rounds: recordRounds });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.setCourse("Blue Rock"));
    expect(result.current.filteredRounds).toHaveLength(1);
    expect(result.current.recordsFor("round-3").map((record) => record.kind)).toEqual(["lowest-score", "fewest-putts"]);
    expect(result.current.recordsFor("round-1")).toEqual([]);
  });
});
