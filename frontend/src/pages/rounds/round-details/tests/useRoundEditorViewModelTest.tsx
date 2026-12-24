import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import type { ReactNode } from "react";
import { pebbleBeachSummary } from "@/testing/fixtures/courses";
import {
  halfMoonBayCourse,
  halfMoonBayRound,
  pebbleBeachCourse,
  scannedRound,
} from "@/testing/fixtures/roundDetails";
import {
  FakeRoundsRepository,
  type FakeRoundsRepositorySeed,
} from "@/testing/fakes/FakeRoundsRepository";
import { Round } from "@/domain";
import type { RoundDto } from "@/types/api";
import { useRoundEditorViewModel } from "../useRoundEditorViewModel";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function renderEditor(round: RoundDto, seed: FakeRoundsRepositorySeed = {}) {
  const repository = new FakeRoundsRepository({ detailRounds: [round], ...seed });
  const hook = renderHook(
    () => useRoundEditorViewModel("user-1", Round.detailFromDto(round), repository),
    { wrapper },
  );
  return { ...hook, repository };
}

describe("useRoundEditorViewModel", () => {
  it("starts on the round's own course and tees, without fetching the course again", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    expect(result.current.editing).toBe(true);
    expect(result.current.course).toEqual({ status: "linked", course: halfMoonBayCourse });
    expect(result.current.linkedName).toBe("Half Moon Bay");
  });

  it("a failed save says why and stays in edit mode", async () => {
    const { result } = renderEditor(halfMoonBayRound, { updateError: "nope" });
    act(() => result.current.start());
    act(() => result.current.save());
    await waitFor(() => expect(result.current.error).toBe("nope"));
    expect(result.current.saving).toBe(false);
    expect(result.current.editing).toBe(true);
  });

  it("cancelling clears a failed save's message", async () => {
    const { result } = renderEditor(halfMoonBayRound, { updateError: "nope" });
    act(() => result.current.start());
    act(() => result.current.save());
    await waitFor(() => expect(result.current.error).toBe("nope"));

    act(() => result.current.cancel());
    expect(result.current.error).toBeNull();
    expect(result.current.editing).toBe(false);
  });

  it("changing course on a linked round goes back to picking", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    act(() => result.current.changeCourse());
    expect(result.current.course).toEqual({ status: "picking" });
    expect(result.current.linkedName).toBeUndefined();
  });

  it("picking a course links that course and matches a compatible tee", async () => {
    const { result } = renderEditor(halfMoonBayRound, { fullCourses: [pebbleBeachCourse] });
    act(() => result.current.start());
    await act(async () => {
      await result.current.pickCourse(pebbleBeachSummary);
    });
    expect(result.current.course.status).toBe("linked");
    expect(result.current.linkedName).toBe("Pebble Beach");
    expect(result.current.teeBox).toBe("Blue");
    expect(result.current.activeCourse?.name).toBe("Pebble Beach");
  });

  it("a course that will not load says why", async () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    await act(async () => {
      await result.current.pickCourse(pebbleBeachSummary);
    });
    expect(result.current.error).not.toBeNull();
    expect(result.current.course).toEqual({ status: "linked", course: halfMoonBayCourse });
  });

  it("closing the course search puts back the round's own course", async () => {
    const { result } = renderEditor(halfMoonBayRound, { fullCourses: [pebbleBeachCourse] });
    act(() => result.current.start());
    await act(async () => {
      await result.current.pickCourse(pebbleBeachSummary);
    });
    act(() => result.current.closeCourseSearch());
    expect(result.current.course).toEqual({ status: "linked", course: halfMoonBayCourse });
  });

  it("saving a newly picked course links it and clears the played name", async () => {
    const { result, repository } = renderEditor(scannedRound, { fullCourses: [pebbleBeachCourse] });
    act(() => result.current.start());
    await act(async () => {
      await result.current.pickCourse(pebbleBeachSummary);
    });
    act(() => result.current.save());
    await waitFor(() => expect(result.current.editing).toBe(false));
    const saved = await repository.getRound("round-4");
    expect(saved.linkedCourse?.id).toBe("course-pebble");
    expect(saved.playedName).toBeNull();
  });

  it("offers to keep the played name while picking, and saving keeps it", async () => {
    const { result, repository } = renderEditor(scannedRound);
    act(() => result.current.start());
    act(() => result.current.changeCourse());
    expect(result.current.playedNameToKeep).toBe("Scanned Scorecard");

    act(() => result.current.keepPlayedName());
    expect(result.current.course).toEqual({ status: "custom", name: "Scanned Scorecard" });
    expect(result.current.playedNameToKeep).toBeNull();

    act(() => result.current.save());
    await waitFor(() => expect(result.current.editing).toBe(false));
    const saved = await repository.getRound("round-4");
    expect(saved.playedName).toBe("Scanned Scorecard");
    expect(saved.linkedCourse).toBeNull();
  });

  it("does not offer the played name while a search is typed", () => {
    const { result } = renderEditor(scannedRound);
    act(() => result.current.start());
    act(() => result.current.changeCourse());
    act(() => result.current.searchCourses("Tor"));
    expect(result.current.playedNameToKeep).toBeNull();
  });

  it("is dirty only once an edit differs from the round", () => {
    const { result } = renderEditor(halfMoonBayRound);
    expect(result.current.dirty).toBe(false);
    act(() => result.current.start());
    expect(result.current.dirty).toBe(false);

    const hole10 = halfMoonBayRound.hole_scores.find((hole) => hole.hole_number === 10);
    const saved = hole10?.strokes ?? null;
    act(() => result.current.setScore(10, "strokes", (saved ?? 0) + 1));
    expect(result.current.dirty).toBe(true);
    act(() => result.current.setScore(10, "strokes", saved));
    expect(result.current.dirty).toBe(false);

    act(() => result.current.setTeeBox("White"));
    expect(result.current.dirty).toBe(true);
    act(() => result.current.cancel());
    expect(result.current.dirty).toBe(false);
  });

  it("opens a hole, steps through the holes in order and stops at the ends", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    act(() => result.current.openHole(1));
    expect(result.current).toMatchObject({ pickerOpen: true, pickedHole: 1, previousHole: null, nextHole: 2 });
    act(() => result.current.stepHole(-1));
    expect(result.current.pickedHole).toBe(1);
    act(() => result.current.stepHole(1));
    expect(result.current).toMatchObject({ pickedHole: 2, previousHole: 1, nextHole: 3 });
    act(() => result.current.openHole(18));
    expect(result.current).toMatchObject({ previousHole: 17, nextHole: null });
  });

  it("clears a score or putts picked again, and sets a typed one", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    act(() => result.current.openHole(5));
    act(() => result.current.pickStrokes(7));
    expect(result.current.scores[5]?.strokes).toBe(7);
    act(() => result.current.pickStrokes(7));
    expect(result.current.scores[5]?.strokes).toBeNull();
    act(() => result.current.typeStrokes(12));
    expect(result.current.scores[5]?.strokes).toBe(12);
    act(() => result.current.pickPutts(3));
    act(() => result.current.pickPutts(3));
    expect(result.current.scores[5]?.putts).toBeNull();
    act(() => result.current.typePutts(5));
    expect(result.current.scores[5]?.putts).toBe(5);
  });

  it("follows the GIR rule from the picker, and keeps picked changes in the draft once it closes", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    act(() => result.current.openHole(6));
    act(() => result.current.pickPutts(1));
    expect(result.current.scores[6]?.gir).toBe(false);
    act(() => result.current.setPickedGir(null));
    expect(result.current.scores[6]?.gir).toBeNull();
    act(() => result.current.closeHole());
    expect(result.current.pickerOpen).toBe(false);
    expect(result.current.scores[6]?.putts).toBe(1);
    expect(result.current.dirty).toBe(true);
  });

  it("closes the picker when the edit is cancelled", () => {
    const { result } = renderEditor(halfMoonBayRound);
    act(() => result.current.start());
    act(() => result.current.openHole(3));
    act(() => result.current.cancel());
    expect(result.current.pickerOpen).toBe(false);
    act(() => result.current.start());
    expect(result.current.pickedHole).toBeNull();
  });

  it("runs the save's follow-up once the round is saved and editing has closed", async () => {
    const { result } = renderEditor(halfMoonBayRound);
    let followUps = 0;
    act(() => result.current.start());
    act(() => result.current.setTeeBox("White"));
    act(() => result.current.save(() => { followUps += 1; }));
    await waitFor(() => expect(followUps).toBe(1));
    expect(result.current.editing).toBe(false);
    expect(result.current.dirty).toBe(false);
  });

  it("does not run the save's follow-up when the save fails", async () => {
    const { result } = renderEditor(halfMoonBayRound, { updateError: "nope" });
    let followedUp = false;
    act(() => result.current.start());
    act(() => result.current.setTeeBox("White"));
    act(() => result.current.save(() => { followedUp = true; }));
    await waitFor(() => expect(result.current.error).toBe("nope"));
    expect(followedUp).toBe(false);
    expect(result.current.dirty).toBe(true);
  });
});
