import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import type { ReactNode } from "react";
import { pebbleBeachSummary } from "@/testing/fixtures/courses";
import {
  halfMoonBayRound,
  ratedHalfMoonBayRound,
  ratedPebbleBeachCourse,
  scannedRound,
} from "@/testing/fixtures/roundDetails";
import {
  FakeRoundsRepository,
  type FakeRoundsRepositorySeed,
} from "@/testing/fakes/FakeRoundsRepository";
import { ROUND_UNAVAILABLE, useRoundDetailPageViewModel } from "../useRoundDetailPageViewModel";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function renderVm(
  roundId: string,
  seed: FakeRoundsRepositorySeed,
) {
  const repository = new FakeRoundsRepository(seed);
  const hook = renderHook(
    () => useRoundDetailPageViewModel("user-1", roundId, repository),
    { wrapper },
  );
  return { ...hook, repository };
}

describe("useRoundDetailPageViewModel", () => {
  it("exposes the loaded round's name, score, and to-par", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played?.course?.name).toBe("Half Moon Bay");
    expect(result.current.played?.score).toBe(78);
    expect(result.current.played?.toPar).toBe(6);
    expect(result.current.dateLine).toMatch(/^\w{3}, \w{3} \d{1,2}, \d{4} · Blue tees · 72.4 \/ 130$/);
    expect(result.current.deleteLine).toMatch(/^Half Moon Bay · \w{3} \d{1,2} · 78$/);
    expect(result.current.teeOptions.map((tee) => tee.name)).toContain("Blue");
    expect(result.current.canLink).toBe(false);
    expect(result.current.showFlow).toBe(true);
  });

  it("shows the handicap index after the round once the server sends it, and hides it while editing", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      handicapEffects: { "round-1": { index_after: 12.4, index_change: -0.3 } },
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.handicapAfter).toEqual({ index: 12.4, change: -0.3 });
    act(() => result.current.enterEditMode());
    expect(result.current.handicapAfter).toBeNull();
  });

  it("has no handicap card while the server sends no index for the round", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.handicapAfter).toBeNull();
  });

  it("clears a hit green that a putts edit rules out", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.enterEditMode());
    expect(result.current.played?.holes.find((hole) => hole.hole === 6)?.gir).toBe(true);
    act(() => result.current.editor.setScore(6, "putts", 1));
    expect(result.current.played?.holes.find((hole) => hole.hole === 6)?.gir).toBe(false);
  });

  it("shows the course handicap and net score the server sent", async () => {
    const { result } = renderVm("round-1", { detailRounds: [ratedHalfMoonBayRound] });
    await waitFor(() => expect(result.current.played?.courseHandicap).toBe(12));
    expect(result.current.played?.netScore).toBe(result.current.played!.score! - 12);
  });

  it("live-totals a cleared hole in edit mode instead of falling back", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.enterEditMode());
    act(() => result.current.editor.setScore(1, "strokes", null));
    expect(result.current.played?.score).toBe(73);
    expect(result.current.played?.holes.find((h) => h.hole === 1)?.strokes).toBeNull();
    expect(result.current.showFlow).toBe(false);
  });

  it("live-totals putts and greens edited in edit mode", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    const frontPutts = result.current.played!.frontNine.putts!;
    expect(result.current.played).toMatchObject({ putts: 32, gir: 7 });
    act(() => result.current.enterEditMode());
    act(() => result.current.editor.setScore(1, "putts", 3));
    act(() => result.current.editor.setGir(1, false));
    expect(result.current.played).toMatchObject({ putts: 34, gir: 6 });
    expect(result.current.played?.frontNine.putts).toBe(frontPutts + 2);
  });

  it("reads yardage from a tee picked in edit mode", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played?.yards).toBe(6500);
    act(() => result.current.enterEditMode());
    act(() => result.current.editor.setTeeBox("White"));
    expect(result.current.played?.yards).toBe(6100);
  });

  it("reads the round against a course picked in edit mode", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [ratedHalfMoonBayRound],
      fullCourses: [ratedPebbleBeachCourse],
    });
    await waitFor(() => expect(result.current.played?.courseHandicap).toBe(12));
    act(() => result.current.enterEditMode());
    await act(async () => {
      await result.current.editor.pickCourse(pebbleBeachSummary);
    });
    expect(result.current.played?.courseHandicap).toBe(16);
  });

  it("shows the saved round once a save lands", async () => {
    const { result, repository } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.enterEditMode());
    act(() => result.current.editor.setScore(1, "strokes", 3));
    act(() => result.current.editor.save());
    await waitFor(() => expect(result.current.editor.editing).toBe(false));
    expect(result.current.played?.score).toBe(76);
    const saved = await repository.getRound("round-1");
    expect(saved.holes.find((hole) => hole.hole === 1)?.strokes).toBe(3);
  });

  it("a failed save shows as the page's action error", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      updateError: "nope",
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.enterEditMode());
    act(() => result.current.editor.save());
    await waitFor(() => expect(result.current.actionError).toBe("nope"));
  });

  it("a failed delete sets actionError and does not report success", async () => {
    const { result, repository } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      deleteError: "nope",
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    let deleted = false;
    act(() => result.current.confirmDeleteRound(() => { deleted = true; }));
    await waitFor(() => expect(result.current.actionError).toBe("nope"));
    expect(deleted).toBe(false);
    expect(repository.deletedIds).toEqual([]);
  });

  it("entering edit mode clears a failed delete's message", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      deleteError: "nope",
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.confirmDeleteRound(() => {}));
    await waitFor(() => expect(result.current.actionError).toBe("nope"));

    act(() => result.current.enterEditMode());
    expect(result.current.actionError).toBeNull();
  });

  it("a round with no course can be linked, and the panel opens and closes", async () => {
    const { result } = renderVm("round-4", { detailRounds: [scannedRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.canLink).toBe(true);
    act(() => result.current.openLinkCourse());
    expect(result.current.showLinkCourse).toBe(true);

    act(() => result.current.closeLinkCourse());
    expect(result.current.showLinkCourse).toBe(false);
  });

  it("edit mode offers no link: the course is picked in the editor", async () => {
    const { result } = renderVm("round-4", { detailRounds: [scannedRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.enterEditMode());
    expect(result.current.canLink).toBe(false);
  });

  it("enter edit closes the view-mode link panel", async () => {
    const { result } = renderVm("round-4", { detailRounds: [scannedRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    act(() => result.current.openLinkCourse());
    expect(result.current.showLinkCourse).toBe(true);
    act(() => result.current.enterEditMode());
    expect(result.current.showLinkCourse).toBe(false);
    expect(result.current.editor.course).toEqual({ status: "custom", name: "Scanned Scorecard" });
  });

  it("a missing round is an error with no retry, not a spinner", async () => {
    const { result } = renderVm("missing", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played).toBeNull();
    expect(result.current.loadError).toBe(ROUND_UNAVAILABLE);
    expect(result.current.canRetryLoad).toBe(false);
  });

  it("someone else's round reads the same as a missing one", async () => {
    const { result } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      othersRoundIds: ["round-1"],
    });
    await waitFor(() => expect(result.current.loadError).toBe(ROUND_UNAVAILABLE));
    expect(result.current.played).toBeNull();
    expect(result.current.canRetryLoad).toBe(false);
  });

  it("a failed load offers a retry that is busy while it runs, then shows the round", async () => {
    const { result, repository } = renderVm("round-1", {
      detailRounds: [halfMoonBayRound],
      roundError: "Could not load this round.",
    });
    await waitFor(() => expect(result.current.loadError).toBe("Could not load this round."));
    expect(result.current.canRetryLoad).toBe(true);
    expect(result.current.retryingLoad).toBe(false);
    repository.store.roundError = null;
    const load = repository.getRound.bind(repository);
    const gate: { finish?: () => void } = {};
    repository.getRound = (id) => new Promise((resolve) => {
      gate.finish = () => resolve(load(id));
    });
    act(() => result.current.retryLoad());
    expect(result.current.retryingLoad).toBe(true);
    expect(result.current.loading).toBe(false);
    expect(result.current.loadError).toBe("Could not load this round.");
    await waitFor(() => expect(gate.finish).toBeDefined());
    act(() => gate.finish?.());
    await waitFor(() => expect(result.current.retryingLoad).toBe(false));
    expect(result.current.loadError).toBeNull();
    expect(result.current.played?.course?.name).toBe("Half Moon Bay");
  });

  it("totals each nine from the round's one list of holes", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played?.holes).toHaveLength(18);
    expect(result.current.played?.frontNine.total).toBe(40);
    expect(result.current.played?.backNine.total).toBe(38);
  });

  it("withholds a nine's total until all nine holes are played", async () => {
    const partial = {
      ...halfMoonBayRound,
      hole_scores: halfMoonBayRound.hole_scores.slice(0, 5),
    };
    const { result } = renderVm("round-1", { detailRounds: [partial] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played?.frontNine.holes).toHaveLength(5);
    expect(result.current.played?.frontNine.total).toBeNull();
    expect(result.current.played?.backNine.holes).toHaveLength(0);
  });

  it("buckets every hole into a score count", async () => {
    const { result } = renderVm("round-1", { detailRounds: [halfMoonBayRound] });
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.played?.scoreCounts).toEqual({
      eagle: 1, birdie: 3, par: 9, bogey: 2, double: 1, triple: 1, quad: 1,
    });
  });
});
