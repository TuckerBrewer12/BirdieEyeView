import { describe, expect, it } from "vitest";
import { BACK_HOLES, FRONT_HOLES } from "@/domain/course";
import { courseResponse } from "@/testing/fakes/courseResponses";
import { pebbleBeachSummary } from "@/testing/fixtures/courses";
import { pebbleBeachCourse } from "@/testing/fixtures/roundDetails";
import {
  BACK_NINE_SCORE, GAP_HOLE, NINE_SCORE, SCANNED_COURSE_NAME, SCORE_ONLY_HOLE, backNineCard, gappedCard, nineCard, scannedCard,
  shotsCard, workedOutCard,
} from "@/testing/fixtures/scan";
import type { HoleEdits } from "@/domain";
import { holeList, holesToCheck, reviewReasons, ringedBelow, scanFailure } from "../present";
import {
  reviewCourseFrom, reviewFromScan, reviewFromSetup, reviewedRound, saveRequestFrom, todayIso,
  withHoleEdit, withNine,
} from "../scanModel";

const draft = reviewFromScan(scannedCard, "2026-10-15");

describe("saveRequestFrom", () => {
  it("keeps the card's name, and its scores, when no course is linked", () => {
    const sent = saveRequestFrom("user-1", draft);
    expect(sent.course_id).toBeUndefined();
    expect(sent.course_name).toBe(SCANNED_COURSE_NAME);
    expect(sent.hole_scores.map((score) => score.strokes)).toEqual(
      scannedCard.round.hole_scores.map((score) => score.strokes),
    );
  });

  it("sends the golfer's edits over what the scan read", () => {
    const edited = withHoleEdit(withHoleEdit(draft, 2, { strokes: 7 }), 2, { putts: 3, gir: false });
    const hole = saveRequestFrom("user-1", edited).hole_scores[1];
    expect(hole).toMatchObject({ hole_number: 2, strokes: 7, putts: 3, green_in_regulation: false });
  });

  it("never sends which values the scan worked out, and sends the ones re-worked after a correction", () => {
    const worked = reviewFromScan(workedOutCard, "2026-10-15");
    const edited = withHoleEdit(withHoleEdit(worked, 3, { strokes: 4 }), 5, { strokes: 5 });
    const sent = saveRequestFrom("user-1", edited).hole_scores;
    expect(sent.flatMap((score) => Object.keys(score))).not.toContain("calculated");
    expect(sent[2]).toMatchObject({ strokes: 4, putts: 3, shots_to_green: 1 });
    expect(sent[4]).toMatchObject({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(saveRequestFrom("user-1", worked).hole_scores[6]).toMatchObject({ strokes: 6, putts: 2, shots_to_green: 4 });
  });

  it("sends nothing the golfer's correction leaves impossible", () => {
    const edited = withHoleEdit(withHoleEdit(reviewFromScan(workedOutCard, "2026-10-15"), 3, { strokes: 0 }), 5, { strokes: 2 });
    const sent = saveRequestFrom("user-1", edited).hole_scores;
    expect(sent[2]).toMatchObject({ putts: null, shots_to_green: 1 });
    expect(sent[4]).toMatchObject({ putts: 2, shots_to_green: null });
  });

  it("links a provider's course by its provider id, under its name", () => {
    const picked = reviewCourseFrom({ ...pebbleBeachSummary, id: "external:9", source: "external", externalId: "ext-9" });
    if ("error" in picked) throw new Error(picked.error);
    const sent = saveRequestFrom("user-1", { ...draft, course: picked.course });
    expect(sent.course_id).toBeUndefined();
    expect(sent.external_course_id).toBe("ext-9");
    expect(sent.course_name).toBe(pebbleBeachSummary.name);
  });

  it("starts a blank card on a typed course name as named, not linked", () => {
    const blank = reviewFromSetup({ course: { id: null, name: "Muni Nine" }, teeBox: "", date: "2026-10-01", holes: 18 }, null);
    expect(blank.course).toEqual({ status: "named", name: "Muni Nine" });
    expect(saveRequestFrom("user-1", blank).course_name).toBe("Muni Nine");
  });
});

describe("the round being checked", () => {
  it("shows the putts worked out again after the score was corrected", () => {
    const worked = reviewFromScan(workedOutCard, "2026-10-15");
    expect(reviewedRound(worked, null).holes[2].putts).toBe(2);
    expect(reviewedRound(withHoleEdit(worked, 3, { strokes: 4 }), null).holes[2].putts).toBe(3);
    expect(reviewedRound(withHoleEdit(worked, 3, { strokes: null }), null).holes[2].putts).toBeNull();
  });

  it.each([
    [5, { strokes: 5 }], [5, { strokes: 2 }], [5, { putts: 1 }], [3, { strokes: 4 }], [7, { putts: 3 }], [7, { putts: 10 }], [1, { strokes: 9 }],
  ])("shows on hole %i, after %o, the same figures it saves", (hole, edit) => {
    const edited = withHoleEdit(reviewFromScan(workedOutCard, "2026-10-15"), hole, edit);
    const shown = reviewedRound(edited, null).holes[hole - 1];
    const { strokes, putts, shots_to_green: shotsToGreen } = saveRequestFrom("user-1", edited).hole_scores[hole - 1];
    expect(shown).toMatchObject({ strokes, putts, shotsToGreen });
  });
});

describe("a card's recorded rows", () => {
  it("are the ones the golfer ticked, kept with the draft", () => {
    expect(reviewFromScan(scannedCard, "2026-10-15", 18, ["score", "shots"]).recorded).toEqual(["score", "shots"]);
  });

  it("are the rows the scan has values in when nobody said", () => {
    expect(reviewFromScan(scannedCard, "2026-10-15").recorded).toEqual(["score", "putts"]);
    expect(reviewFromScan(shotsCard, "2026-10-15").recorded).toEqual(["score", "putts", "shots"]);
  });

  it("are nothing to check against for a card filled in by hand", () => {
    const blank = reviewFromSetup({ course: null, teeBox: "", date: "2026-10-01", holes: 18 }, null);
    expect(blank.recorded).toBeNull();
  });

  it("go with the draft onto the nine the golfer plays", () => {
    const back = withNine(reviewFromScan(nineCard, "2026-10-15", 9, ["score", "putts"]), "back");
    expect(back.recorded).toEqual(["score", "putts"]);
  });
});

describe("the figures on a hole the golfer filled in", () => {
  const gapped = reviewFromScan(gappedCard, "2026-10-15", 18, ["score", "putts", "shots"]);
  const saved = (draft: typeof gapped, hole: number) => saveRequestFrom("user-1", draft).hole_scores[hole - 1];

  it("fills a score from typed shots to green and putts, and shows it on the card", () => {
    const filled = withHoleEdit(withHoleEdit(gapped, GAP_HOLE, { shots: 3 }), GAP_HOLE, { putts: 2 });
    expect(saved(filled, GAP_HOLE)).toMatchObject({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(reviewedRound(filled, null).holes[GAP_HOLE - 1]).toMatchObject({ strokes: 5, putts: 2, shotsToGreen: 3 });
  });

  it("works the other of putts and shots out from a score and the one typed", () => {
    const typed = withHoleEdit(gapped, SCORE_ONLY_HOLE, { shots: 6 });
    expect(saved(typed, SCORE_ONLY_HOLE)).toMatchObject({ strokes: 6, putts: 0, shots_to_green: 6 });
    expect(reviewedRound(typed, null).holes[SCORE_ONLY_HOLE - 1]).toMatchObject({ putts: 0, shotsToGreen: 6 });
  });

  it("sends a hole cleared completely as a blank hole", () => {
    const cleared = withHoleEdit(reviewFromScan(shotsCard, "2026-10-15", 18, ["score", "putts", "shots"]), 2, {
      strokes: null, putts: null, shots: null,
    });
    expect(saved(cleared, 2)).toMatchObject({ strokes: null, putts: null, shots_to_green: null });
    expect(reviewedRound(cleared, null).holes[1]).toMatchObject({ strokes: null, putts: null, shotsToGreen: null });
  });

  it("works nothing out on a card filled in by hand", () => {
    const blank = reviewFromSetup({ course: null, teeBox: "", date: "2026-10-01", holes: 18 }, null);
    const typed = withHoleEdit(withHoleEdit(blank, 1, { strokes: 5 }), 1, { putts: 2 });
    expect(saveRequestFrom("user-1", typed).hole_scores[0]).toMatchObject({ strokes: 5, putts: 2, shots_to_green: null });
  });

  const EDITS: HoleEdits[number][] = [
    { shots: 3 }, { shots: 3, putts: 2 }, { putts: 2 }, { putts: 0 }, { putts: 0, shots: 6 }, { strokes: 4 }, { strokes: null },
    { shots: null }, { putts: null }, { strokes: null, putts: null, shots: null }, { shots: 9, putts: 9 }, { shots: 11 }, { strokes: 2, putts: 2 },
  ];

  it.each([GAP_HOLE, SCORE_ONLY_HOLE, 12])("shows on hole %i, after any of these edits, the same figures it saves", (hole) => {
    for (const edit of EDITS) {
      const edited = withHoleEdit(gapped, hole, edit);
      const shown = reviewedRound(edited, null).holes[hole - 1];
      const { strokes, putts, shots_to_green: shotsToGreen } = saved(edited, hole);
      expect(shown, JSON.stringify(edit)).toMatchObject({ strokes, putts, shotsToGreen });
    }
  });

  it("shows and saves the same for each edit in turn on one hole", () => {
    let edited = gapped;
    for (const edit of EDITS) {
      edited = withHoleEdit(edited, GAP_HOLE, edit);
      const { strokes, putts, shots_to_green: shotsToGreen } = saved(edited, GAP_HOLE);
      expect(reviewedRound(edited, null).holes[GAP_HOLE - 1], JSON.stringify(edit)).toMatchObject({ strokes, putts, shotsToGreen });
    }
  });
});

describe("a nine", () => {
  it("is saved as the front nine only when 9 holes was chosen", () => {
    expect(saveRequestFrom("user-1", reviewFromScan(nineCard, "2026-10-15", 9)).nine).toBe("front");
    expect(saveRequestFrom("user-1", draft)).not.toHaveProperty("nine");
  });

  it("starts a blank card of nine holes by hand, on a picked eighteen-hole course too", () => {
    const setup = { course: { id: null, name: "Muni Nine" }, teeBox: "", date: "2026-10-01", holes: 9 as const };
    const named = reviewFromSetup(setup, null);
    expect(named.nine).toBe("front");
    expect(named.scan.round.hole_scores.map((score) => score.hole_number)).toEqual(FRONT_HOLES);
    const picked = reviewFromSetup({ ...setup, course: { id: pebbleBeachCourse.id, name: "Pebble Beach" } }, pebbleBeachCourse);
    expect(picked.scan.round.hole_scores.map((score) => score.hole_number)).toEqual(FRONT_HOLES);
    expect(picked.scan.round.course?.holes.map((hole) => hole.number)).toEqual(FRONT_HOLES);
    expect(saveRequestFrom("user-1", picked)).toMatchObject({ nine: "front", course_id: pebbleBeachCourse.id });
  });
});

describe("front nine or back nine", () => {
  const holesOf = (sent: { hole_number: number }[]) => sent.map((score) => score.hole_number);
  const strokesOf = (draft: ReturnType<typeof reviewFromScan>) =>
    reviewedRound(draft, null).holes.map((hole) => [hole.hole, hole.strokes]);

  it("starts on the nine the scan's holes are on", () => {
    const back = reviewFromScan(backNineCard, "2026-10-15", 9);
    expect(back.nine).toBe("back");
    expect(saveRequestFrom("user-1", back)).toMatchObject({ nine: "back" });
    expect(holesOf(saveRequestFrom("user-1", back).hole_scores)).toEqual(BACK_HOLES);
    expect(reviewFromScan(nineCard, "2026-10-15", 9).nine).toBe("front");
  });

  it("starts on the front nine, and saves only it, when the scan can't say which nine was played", () => {
    const unknown = reviewFromScan(scannedCard, "2026-10-15", 9);
    expect(unknown.nine).toBe("front");
    expect(holesOf(saveRequestFrom("user-1", unknown).hole_scores)).toEqual(FRONT_HOLES);
    expect(reviewedRound(unknown, null).score).toBe(NINE_SCORE);
  });

  it("renumbers a scanned nine onto the nine chosen, edits and the card's pars with it, and back again", () => {
    const front = withHoleEdit(reviewFromScan(nineCard, "2026-10-15", 9), 2, { strokes: 7 });
    const back = withNine(front, "back");

    const sent = saveRequestFrom("user-1", back);
    expect(sent.nine).toBe("back");
    expect(holesOf(sent.hole_scores)).toEqual(BACK_HOLES);
    expect(sent.hole_scores[1].strokes).toBe(7);
    expect(sent.course_holes?.map((hole) => [hole.hole_number, hole.par])).toEqual(
      nineCard.round.course!.holes.map((hole) => [hole.number + 9, hole.par]),
    );
    expect(strokesOf(back)).toEqual(strokesOf(front).map(([hole, strokes]) => [hole! + 9, strokes]));
    expect(withNine(back, "front")).toEqual(front);
  });

  it("uses a linked eighteen-hole course's pars for the nine chosen", () => {
    const front = { ...reviewFromScan(nineCard, "2026-10-15", 9), course: { status: "linked" as const, id: pebbleBeachCourse.id, externalId: null, name: "Pebble Beach" } };
    const back = reviewedRound(withNine(front, "back"), pebbleBeachCourse);
    expect(back.holes.map((hole) => hole.par)).toEqual(pebbleBeachCourse.holes.slice(9).map((hole) => hole.par));
    expect(back.par).toBe(pebbleBeachCourse.back_nine_par);
  });

  it("switches between the scan's own nines when it read both", () => {
    const front = reviewFromScan(scannedCard, "2026-10-15", 9);
    const back = withNine(front, "back");
    expect(reviewedRound(back, null).score).toBe(BACK_NINE_SCORE);
    expect(back.holes).toEqual(front.holes);
  });
});

describe("a round entered by hand on a nine-hole course", () => {
  const nineHoleCourse = courseResponse({
    id: "course-nine", name: "Muni Nine", location: null, par: 36,
    holes: FRONT_HOLES.map((number) => ({ number, par: 4, handicap: number })),
    tees: [{ color: "Blue", total_yardage: null, hole_yardages: {}, slope_rating: 113, course_rating: 35, course_handicap: 7, front_nine_course_handicap: 7 }],
  });

  it("counts as a nine with the course's handicap while 18 holes stays chosen", () => {
    const setup = { course: { id: nineHoleCourse.id, name: "Muni Nine" }, teeBox: "Blue", date: "2026-10-01", holes: 18 as const };
    let draft = reviewFromSetup(setup, nineHoleCourse);
    for (const hole of FRONT_HOLES) draft = withHoleEdit(draft, hole, { strokes: 5 });

    const round = reviewedRound(draft, nineHoleCourse);
    expect(round.playedNine).toBe("front");
    expect([round.score, round.courseHandicap, round.netScore]).toEqual([45, 7, 38]);
  });
});

describe("todayIso", () => {
  it("is the golfer's day, not UTC's, in the evening", () => {
    expect(todayIso(new Date(2026, 5, 14, 20))).toBe("2026-06-14");
  });
});

describe("holeList", () => {
  it("reads one, two or more holes as a phrase", () => {
    expect(holeList([3])).toBe("hole 3");
    expect(holeList([3, 7])).toBe("holes 3 and 7");
    expect(holeList([3, 7, 12])).toBe("holes 3, 7 and 12");
  });
});

describe("ringedBelow", () => {
  it("words where the scores to check are as a sentence", () => {
    expect(ringedBelow([4])).toBe("Hole 4 is ringed below.");
    expect(ringedBelow([4, 11])).toBe("Holes 4 and 11 are ringed below.");
  });
});

describe("reviewReasons", () => {
  it("says each reason once, after the holes it's about, and the card's own note without a hole", () => {
    const notes = [
      { hole: null, message: "Check they're yours." }, { hole: 2, message: "no score." },
      { hole: 5, message: "no putts." }, { hole: 10, message: "no score." }, { hole: 11, message: "no score." },
    ];
    expect(reviewReasons(notes)).toEqual([
      { where: null, message: "Check they're yours." },
      { where: "Holes 2, 10 and 11", message: "no score." },
      { where: "Hole 5", message: "no putts." },
    ]);
  });

  it("counts a hole once however many reasons it has, and a ringed hole with none", () => {
    expect(holesToCheck([4, 11], [{ hole: 4, message: "a" }, { hole: 4, message: "b" }, { hole: null, message: "c" }])).toBe(2);
    expect(holesToCheck([], [{ hole: null, message: "c" }])).toBe(0);
  });
});

describe("scanFailure", () => {
  it("doesn't say the title twice when the message opens with it", () => {
    expect(scanFailure("Couldn't read this card. Try a flatter, brighter photo.")).toEqual({
      title: "Couldn't read this card.",
      detail: "Try a flatter, brighter photo.",
    });
  });

  it("keeps the server's own reason whole under the title", () => {
    expect(scanFailure("No player row named Tucker.").detail).toBe("No player row named Tucker.");
  });
});
