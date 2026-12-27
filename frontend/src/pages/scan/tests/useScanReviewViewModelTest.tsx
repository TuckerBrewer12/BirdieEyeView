import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { useState, type ReactNode } from "react";
import { FakeCoursesRepository } from "@/testing/fakes/FakeCoursesRepository";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { FakeScanRepository } from "@/testing/fakes/FakeScanRepository";
import { pebbleBeach, pebbleBeachSummary } from "@/testing/fixtures/courses";
import { muniNineCourse, pebbleBeachCourse, ratedPebbleBeachCourse } from "@/testing/fixtures/roundDetails";
import {
  GAP_HOLE, SCANNED_COURSE_NAME, SCORE_ONLY_HOLE, backNineCard, gappedCard, nineCard, nineOfEighteenCard, scannedCard,
  scannedTeeCard, UNSURE_HOLES, unsureCard, unsureNineCard,
} from "@/testing/fixtures/scan";
import { BACK_HOLES, FRONT_HOLES } from "@/domain/course";
import { REVIEW_REASONS } from "@/testing/fakes/scanResponses";
import type { RoundFormat } from "@/domain";
import type { ScanDto } from "@/types/api";
import { reviewFromScan } from "../scanModel";
import { newScanSession, ScanSessionContext, type ScanSession } from "../scanSession";
import { useScanReviewViewModel, type ScanReviewRepositories } from "../useScanReviewViewModel";

const TODAY = "2026-10-15";

function renderReview(card: ScanDto = scannedCard, linkable = pebbleBeachCourse, format: RoundFormat = 18) {
  const rounds = new FakeRoundsRepository();
  const scan = new FakeScanRepository({ store: rounds.store });
  const courses = new FakeCoursesRepository([pebbleBeach]);
  courses.fullCourses = [linkable];
  const repositories: ScanReviewRepositories = { scan, courses };
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const sessions: ScanSession[] = [];

  function Wrapper({ children }: { children: ReactNode }) {
    const [session, setSession] = useState<ScanSession>(() => ({
      ...newScanSession(TODAY),
      review: reviewFromScan(card, TODAY, format),
    }));
    sessions.push(session);
    return (
      <QueryClientProvider client={client}>
        <ScanSessionContext.Provider value={{ session, setSession, readingRef: { current: null } }}>{children}</ScanSessionContext.Provider>
      </QueryClientProvider>
    );
  }

  const view = renderHook(() => useScanReviewViewModel("user-1", repositories), { wrapper: Wrapper });
  return { ...view, scan, rounds, courses, session: () => sessions[sessions.length - 1] };
}

const cardScore = scannedCard.round.hole_scores.reduce((total, score) => total + (score.strokes ?? 0), 0);

describe("useScanReviewViewModel", () => {
  it("reads the scanned card as a round, under the name read off it", () => {
    const { result } = renderReview();
    const { round } = result.current;
    expect(round?.course?.name).toBe(SCANNED_COURSE_NAME);
    expect(round?.score).toBe(cardScore);
    expect(round?.toPar).toBe(cardScore - scannedCard.round.course!.par!);
    expect(result.current.teeBox).toBe("Blue");
    expect(result.current.date).toBe(TODAY);
    expect(result.current.toCheck).toEqual([]);
  });

  it("marks the scores the scan wasn't sure of, until the golfer types over them", () => {
    const { result } = renderReview(unsureCard);
    expect(result.current.toCheck).toEqual(UNSURE_HOLES);

    act(() => result.current.setStrokes(4, 5));

    expect(result.current.toCheck).toEqual([11]);
    expect(result.current.round?.holes.find((hole) => hole.hole === 4)?.strokes).toBe(5);
  });

  it("moves a nine's reasons to the back nine with its holes, corrections kept", () => {
    const { result } = renderReview(unsureNineCard, pebbleBeachCourse, 9);
    expect(result.current.notes.map((note) => note.hole)).toEqual([null, 2, 4]);

    act(() => result.current.setStrokes(4, 5));
    act(() => result.current.setNine("back"));

    expect(result.current.notes.map((note) => note.hole)).toEqual([null, 11]);
    act(() => result.current.setPutts(11, 2));
    expect(result.current.notes.map((note) => note.hole)).toEqual([null]);
    expect(result.current.toCheck).toEqual([]);
  });

  it("previews typed strokes, putts and greens on the round", () => {
    const { result } = renderReview();
    act(() => result.current.setStrokes(1, 3));
    act(() => result.current.setPutts(1, 1));
    act(() => result.current.setGir(1, true));

    const hole = result.current.round?.holes[0];
    expect(hole).toMatchObject({ strokes: 3, putts: 1, gir: true, toPar: -1, kind: "birdie" });
    expect(result.current.round?.score).toBe(cardScore - 2);
  });

  it("waits to save while a hole is half filled, and says what it needs, until it is filled or cleared", () => {
    const { result } = renderReview(gappedCard);
    expect(result.current.recordsShots).toBe(true);
    expect(result.current.canSave).toBe(false);
    expect(result.current.notes).toEqual([
      { hole: GAP_HOLE, message: REVIEW_REASONS.strokesMissing },
      { hole: SCORE_ONLY_HOLE, message: "add the shots to green and putts." },
    ]);

    act(() => result.current.setShots(SCORE_ONLY_HOLE, 4));
    act(() => result.current.setStrokes(GAP_HOLE, 5));
    expect(result.current.canSave).toBe(false);
    expect(result.current.notes).toEqual([{ hole: GAP_HOLE, message: "add the shots to green and putts." }]);

    act(() => result.current.setStrokes(GAP_HOLE, null));
    expect(result.current.canSave).toBe(true);
    expect(result.current.notes).toEqual([{ hole: GAP_HOLE, message: REVIEW_REASONS.strokesMissing }]);
  });

  it("keeps a half-filled hole's wait when the scan also gave it a reason, and shows only what it waits for", () => {
    const { result } = renderReview(gappedCard);
    act(() => result.current.setShots(SCORE_ONLY_HOLE, 4));
    act(() => result.current.setPutts(GAP_HOLE, 2));

    expect(result.current.canSave).toBe(false);
    expect(result.current.notes).toEqual([{ hole: GAP_HOLE, message: "add the shots to green." }]);
  });

  it("previews shots to green typed on the round, and the score they fill in", () => {
    const { result } = renderReview(gappedCard);
    act(() => result.current.setShots(GAP_HOLE, 3));
    act(() => result.current.setPutts(GAP_HOLE, 2));

    expect(result.current.round?.holes[GAP_HOLE - 1]).toMatchObject({ strokes: 5, putts: 2, shotsToGreen: 3 });
  });

  it("saves a hole filled from shots to green and putts, and a hole cleared as blank", async () => {
    const { result, scan } = renderReview(gappedCard);
    act(() => result.current.setShots(GAP_HOLE, 3));
    act(() => result.current.setPutts(GAP_HOLE, 2));
    act(() => result.current.setShots(SCORE_ONLY_HOLE, 4));
    for (const cell of [result.current.setStrokes, result.current.setPutts, result.current.setShots]) {
      act(() => cell(12, null));
    }
    act(() => result.current.nameCourse("Half Moon Bay"));
    act(() => result.current.save());

    await waitFor(() => expect(scan.saveRequests).toHaveLength(1));
    const holes = scan.saveRequests[0].hole_scores;
    expect(holes[GAP_HOLE - 1]).toMatchObject({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(holes[SCORE_ONLY_HOLE - 1]).toMatchObject({ strokes: 6, putts: 2, shots_to_green: 4 });
    expect(holes[11]).toMatchObject({ strokes: null, putts: null, shots_to_green: null });
  });

  it("links a picked course, reads the card against it, and offers its tees", async () => {
    const { result } = renderReview();

    act(() => result.current.pickCourse(pebbleBeachSummary));

    expect(result.current.linkedName).toBe(pebbleBeachSummary.name);
    expect(result.current.round?.course?.name).toBe(pebbleBeachSummary.name);
    await waitFor(() => expect(result.current.tees.map((tee) => tee.name)).toEqual(["Blue"]));
    expect(result.current.round?.holes.map((hole) => hole.par)).toEqual(
      pebbleBeachCourse.holes.map((hole) => hole.par),
    );
  });

  it("refuses a provider's course with no provider id, and says why", () => {
    const { result } = renderReview();

    act(() =>
      result.current.pickCourse({ ...pebbleBeachSummary, id: "external:1", source: "external", externalId: null }),
    );

    expect(result.current.error).toMatch(/missing provider ID/);
    expect(result.current.linkedName).toBeUndefined();
  });

  it("offers the card's name while picking, and keeps it without a link", () => {
    const { result } = renderReview();
    expect(result.current.nameToKeep).toBe(SCANNED_COURSE_NAME);

    act(() => result.current.nameCourse(result.current.nameToKeep!));

    expect(result.current.customName).toBe(SCANNED_COURSE_NAME);
    expect(result.current.nameToKeep).toBeNull();
  });

  it("changing a linked course reopens the search on its name", () => {
    const { result } = renderReview();
    act(() => result.current.pickCourse(pebbleBeachSummary));

    act(() => result.current.changeCourse());

    expect(result.current.linkedName).toBeUndefined();
    expect(result.current.courseSearch.query).toBe(pebbleBeachSummary.name);
  });

  it("nets the card off the course handicap the server sent for the tee", () => {
    const teeCard: ScanDto = { ...scannedCard, round: scannedTeeCard };
    const { result } = renderReview(teeCard);
    const gross = scannedTeeCard.hole_scores.reduce((total, score) => total + (score.strokes ?? 0), 0);
    expect(result.current.round).toMatchObject({ courseHandicap: 13, netScore: gross - 13 });
  });

  it("takes the linked course's course handicap for the tee picked", async () => {
    const { result } = renderReview(scannedCard, ratedPebbleBeachCourse);
    act(() => result.current.pickCourse(pebbleBeachSummary));
    act(() => result.current.setTeeBox("Blue"));
    await waitFor(() => expect(result.current.round?.courseHandicap).toBe(16));
  });

  it("saves the card as edited, against the linked course, and ends the scan on the saved round", async () => {
    const { result, scan, session } = renderReview(unsureCard);
    act(() => result.current.setStrokes(4, 6));
    act(() => result.current.setTeeBox("White"));
    act(() => result.current.setDate("2026-10-02"));
    act(() => result.current.pickCourse(pebbleBeachSummary));

    act(() => result.current.save());

    await waitFor(() => expect(session().savedRoundId).toMatch(/^scanned-/));
    const [sent] = scan.saveRequests;
    expect(sent.course_id).toBe(pebbleBeachSummary.id);
    expect(sent.tee_box).toBe("White");
    expect(sent.date).toBe("2026-10-02");
    expect(sent.hole_scores.find((score) => score.hole_number === 4)?.strokes).toBe(6);
    expect(session().review).toBeNull();
  });

  it("saves under the typed name when no course is linked", async () => {
    const { result, scan, session } = renderReview();
    act(() => result.current.nameCourse("Muni Nine"));

    act(() => result.current.save());

    await waitFor(() => expect(session().savedRoundId).not.toBeNull());
    expect(scan.saveRequests[0].course_name).toBe("Muni Nine");
    expect(scan.saveRequests[0].course_id).toBeUndefined();
  });

  it("offers front or back only for a nine, starting on the nine the card's holes are on", () => {
    expect(renderReview().result.current.nine).toBeNull();
    expect(renderReview(nineCard, pebbleBeachCourse, 9).result.current.nine).toBe("front");
    const { result } = renderReview(backNineCard, pebbleBeachCourse, 9);
    expect(result.current.nine).toBe("back");
    expect(result.current.round?.holes.map((hole) => hole.hole)).toEqual(BACK_HOLES);
  });

  it("renumbers the holes onto the nine the golfer picks, and saves that nine", async () => {
    const { result, scan, session } = renderReview(nineCard, pebbleBeachCourse, 9);
    const strokes = result.current.round?.holes.map((hole) => hole.strokes);

    act(() => result.current.setNine("back"));

    expect(result.current.nine).toBe("back");
    expect(result.current.round?.holes.map((hole) => [hole.hole, hole.strokes])).toEqual(
      BACK_HOLES.map((hole, i) => [hole, strokes?.[i]]),
    );
    act(() => result.current.save());
    await waitFor(() => expect(session().savedRoundId).not.toBeNull());
    expect(scan.saveRequests[0].nine).toBe("back");
    expect(scan.saveRequests[0].hole_scores.map((score) => score.hole_number)).toEqual(BACK_HOLES);
  });

  it("takes a linked eighteen-hole course's pars and yardages for the nine picked", async () => {
    const yards = Object.fromEntries([...FRONT_HOLES, ...BACK_HOLES].map((hole) => [hole, 300 + hole]));
    const linkable = { ...pebbleBeachCourse, tees: pebbleBeachCourse.tees.map((tee) => ({ ...tee, hole_yardages: yards })) };
    const { result } = renderReview(nineCard, linkable, 9);
    act(() => result.current.pickCourse(pebbleBeachSummary));
    act(() => result.current.setTeeBox("Blue"));
    await waitFor(() => expect(result.current.tees.map((tee) => tee.name)).toEqual(["Blue"]));

    act(() => result.current.setNine("back"));

    expect(result.current.round?.holes.map((hole) => [hole.hole, hole.par, hole.yardage])).toEqual(
      BACK_HOLES.map((hole) => [hole, pebbleBeachCourse.holes[hole - 1].par, 300 + hole]),
    );
  });

  it("puts a nine on a linked nine-hole course's own holes, scores and edits kept, with no front or back to pick", async () => {
    const { result, scan, session } = renderReview(backNineCard, muniNineCourse, 9);
    const strokes = result.current.round?.holes.map((hole) => hole.strokes);
    act(() => result.current.setStrokes(12, 8));

    act(() => result.current.pickCourse({ ...pebbleBeachSummary, id: muniNineCourse.id!, name: "Muni Nine", holeCount: 9 }));

    await waitFor(() => expect(result.current.round?.holes.map((hole) => hole.hole)).toEqual(FRONT_HOLES));
    expect(result.current.nine).toBeNull();
    expect(result.current.round?.holes.map((hole) => hole.strokes)).toEqual(strokes?.map((s, i) => (i === 2 ? 8 : s)));
    act(() => result.current.save());
    await waitFor(() => expect(session().savedRoundId).not.toBeNull());
    expect(scan.saveRequests[0]).toMatchObject({ course_id: muniNineCourse.id, nine: "front" });
    expect(scan.saveRequests[0].hole_scores.map((score) => score.hole_number)).toEqual(FRONT_HOLES);
  });

  it("holds a back nine's save until the linked course shows which holes it has", async () => {
    const { result, scan } = renderReview(backNineCard, muniNineCourse, 9);
    expect(result.current.canSave).toBe(true);
    act(() => result.current.pickCourse({ ...pebbleBeachSummary, id: muniNineCourse.id!, name: "Muni Nine", holeCount: 9 }));

    expect(result.current.canSave).toBe(false);
    act(() => result.current.save());
    await waitFor(() => expect(result.current.canSave).toBe(true));

    expect(scan.saveRequests).toEqual([]);
    act(() => result.current.save());
    await waitFor(() => expect(scan.saveRequests).toHaveLength(1));
    expect(scan.saveRequests[0].hole_scores.map((score) => score.hole_number)).toEqual(FRONT_HOLES);
  });

  it("puts the back nine picked from a card read on both nines onto a linked nine-hole course's holes, edits kept", async () => {
    const both: ScanDto = {
      ...scannedCard,
      round: {
        ...scannedCard.round,
        hole_scores: scannedCard.round.hole_scores.map((score) => ({ ...score, strokes: score.hole_number <= 9 ? 4 : 6 })),
      },
    };
    const { result, scan, session } = renderReview(both, muniNineCourse, 9);
    act(() => result.current.setNine("back"));
    act(() => result.current.setStrokes(10, 8));

    act(() => result.current.pickCourse({ ...pebbleBeachSummary, id: muniNineCourse.id!, name: "Muni Nine", holeCount: 9 }));

    await waitFor(() => expect(result.current.round?.holes.map((hole) => hole.hole)).toEqual(FRONT_HOLES));
    const carried = [8, 6, 6, 6, 6, 6, 6, 6, 6];
    expect(result.current.round?.holes.map((hole) => hole.strokes)).toEqual(carried);
    act(() => result.current.save());
    await waitFor(() => expect(session().savedRoundId).not.toBeNull());
    expect(scan.saveRequests[0].nine).toBe("front");
    expect(scan.saveRequests[0].hole_scores.map((score) => [score.hole_number, score.strokes])).toEqual(
      FRONT_HOLES.map((hole, i) => [hole, carried[i]]),
    );
  });

  it("forgets a failed save once the golfer links a course", async () => {
    const { result, rounds } = renderReview();
    rounds.store.saveError = "Link a course or type the course name to save this round.";
    act(() => result.current.save());
    await waitFor(() => expect(result.current.error).toBe("Link a course or type the course name to save this round."));

    act(() => result.current.pickCourse(pebbleBeachSummary));

    await waitFor(() => expect(result.current.error).toBeNull());
  });

  it("forgets a failed save once the golfer types a course name", async () => {
    const { result, rounds } = renderReview();
    rounds.store.saveError = "Link a course or type the course name to save this round.";
    act(() => result.current.save());
    await waitFor(() => expect(result.current.error).toBe("Link a course or type the course name to save this round."));

    act(() => result.current.nameCourse("Muni Nine"));

    await waitFor(() => expect(result.current.error).toBeNull());
  });

  it("marks the course field once a save goes out with no course, until one is named", async () => {
    const { result, rounds } = renderReview();
    rounds.store.saveError = "Link a course or type the course name to save this round.";
    expect(result.current.courseMissing).toBe(true);
    expect(result.current.courseInvalid).toBe(false);

    act(() => result.current.save());
    await waitFor(() => expect(result.current.courseInvalid).toBe(true));

    act(() => result.current.nameCourse("Muni Nine"));

    expect(result.current.courseMissing).toBe(false);
    expect(result.current.courseInvalid).toBe(false);
  });

  it("keeps a save in flight going when a course is linked meanwhile", async () => {
    const { result, scan } = renderReview();
    scan.save = () => new Promise<string>(() => {});
    act(() => result.current.save());
    await waitFor(() => expect(result.current.saving).toBe(true));

    act(() => result.current.pickCourse(pebbleBeachSummary));

    expect(result.current.saving).toBe(true);
  });

  it("keeps the card and says why when saving fails, and forgets the failure on reset", async () => {
    const { result, rounds, session } = renderReview();
    rounds.store.saveError = "That round could not be saved.";

    act(() => result.current.save());

    await waitFor(() => expect(result.current.error).toBe("That round could not be saved."));
    expect(result.current.saving).toBe(false);
    expect(session().review).not.toBeNull();

    act(() => result.current.reset());
    await waitFor(() => expect(result.current.error).toBeNull());
  });

  describe("the course's holes", () => {
    it("is asked for a front nine at a new course, with 18 chosen, and saves without it", async () => {
      const { result, scan, session } = renderReview(nineCard, pebbleBeachCourse, 9);
      expect(result.current.asksCourseHoles).toBe(true);
      expect(result.current.courseHoles).toBe(18);

      act(() => result.current.save());
      await waitFor(() => expect(session().savedRoundId).not.toBeNull());
      expect(scan.saveRequests[0]).not.toHaveProperty("course_total_holes");
    });

    it("sends 9 once the golfer chooses it", async () => {
      const { result, scan, session } = renderReview(nineCard, pebbleBeachCourse, 9);
      act(() => result.current.setCourseHoles(9));
      expect(result.current.courseHoles).toBe(9);

      act(() => result.current.save());
      await waitFor(() => expect(session().savedRoundId).not.toBeNull());
      expect(scan.saveRequests[0].course_total_holes).toBe(9);
    });

    it("goes with a back nine or a picked saved course, and comes back with the front nine at a new course", () => {
      const { result } = renderReview(nineCard, pebbleBeachCourse, 9);
      act(() => result.current.setNine("back"));
      expect(result.current.asksCourseHoles).toBe(false);
      act(() => result.current.setNine("front"));
      expect(result.current.asksCourseHoles).toBe(true);

      act(() => result.current.pickCourse(pebbleBeachSummary));
      expect(result.current.asksCourseHoles).toBe(false);
      act(() => result.current.changeCourse());
      expect(result.current.asksCourseHoles).toBe(true);
    });

    it("is not asked when the card shows 18 holes, and sends 18", async () => {
      const { result, scan, session } = renderReview(nineOfEighteenCard, pebbleBeachCourse, 9);
      expect(result.current.asksCourseHoles).toBe(false);

      act(() => result.current.save());
      await waitFor(() => expect(session().savedRoundId).not.toBeNull());
      expect(scan.saveRequests[0].course_total_holes).toBe(18);
    });

    it("holds a half-filled hole on the back nine of an 18-hole course, then saves that nine without the front's layout", async () => {
      const { result, scan, session } = renderReview(nineOfEighteenCard, pebbleBeachCourse, 9);
      act(() => result.current.setNine("back"));
      act(() => result.current.setStrokes(13, null));
      expect(result.current.notes).toEqual([{ hole: 13, message: "add the score." }]);
      expect(result.current.canSave).toBe(false);
      expect(result.current.round).toMatchObject({ holesPlayed: 8, format: 9 });

      act(() => result.current.setStrokes(13, 5));
      expect(result.current.canSave).toBe(true);
      act(() => result.current.save());
      await waitFor(() => expect(session().savedRoundId).not.toBeNull());
      expect(scan.saveRequests[0]).toMatchObject({ nine: "back", course_holes: [] });
      expect(scan.saveRequests[0].hole_scores[3]).toMatchObject({ hole_number: 13, strokes: 5 });
    });
  });
});
