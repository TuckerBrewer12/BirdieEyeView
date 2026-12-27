import { describe, expect, it } from "vitest";
import { BACK_HOLES, FRONT_HOLES, courseSummaryFrom } from "@/domain/course";
import type { CourseDto, SaveScanRequestDto } from "@/types/api";
import { courseResponse } from "@/testing/fakes/courseResponses";
import { pebbleBeachSummary } from "@/testing/fixtures/courses";
import {
  backNineOnlyCourse, frontNineOnlyCourse, muniNineCourse, pebbleBeachCourse, toCourseSummary,
} from "@/testing/fixtures/roundDetails";
import {
  BACK_NINE_SCORE, GAP_HOLE, NINE_SCORE, NINE_YARDS, SCANNED_COURSE_NAME, SCORE_ONLY_HOLE, backNineCard, gappedCard, nineCard,
  nineCardWithTee, nineOfEighteenCard, scannedCard, shotsCard, workedOutCard,
} from "@/testing/fixtures/scan";
import type { HoleEdits } from "@/domain";
import type { PhotoFailure } from "@/domain/scanReport";
import { photoFailuresOf, ScanFailedError } from "@/lib/scanReports";
import { NEITHER_PHOTO_READ, PHOTOS_THAT_DONT_PAIR, SECOND_PHOTO_UNREAD, unreadCardReply } from "@/testing/fakes/scanResponses";
import { cardPhotos, holeList, holesToCheck, reviewReasons, ringedBelow, scanFailure } from "../present";
import {
  asksCourseHoles, onNineHoleLayout, reviewCourseFrom, reviewFromScan, reviewFromSetup, reviewedRound, saveRequestFrom, todayIso,
  withCourseHoles, withHoleEdit, withNine, type ScanReviewDraft,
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
    const front = { ...reviewFromScan(nineCard, "2026-10-15", 9), course: { status: "linked" as const, id: pebbleBeachCourse.id, externalId: null, name: "Pebble Beach", holeCount: 18 } };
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

function factsOn(sent: SaveScanRequestDto, holes: readonly number[]): string[] {
  const named = (hole: number | string) => holes.includes(Number(hole));
  return [
    ...(sent.course_holes ?? []).flatMap(({ hole_number, par, handicap }) =>
      named(hole_number) ? [par != null && `par ${hole_number}`, handicap != null && `index ${hole_number}`] : [],
    ),
    ...Object.keys(sent.tee_yardages ?? {}).filter(named).map((hole) => `yards ${hole}`),
    ...(sent.all_tees ?? []).flatMap((tee) => Object.keys(tee.hole_yardages ?? {}).filter(named).map((hole) => `tee yards ${hole}`)),
  ].filter((fact): fact is string => typeof fact === "string");
}

const NINE_FACTS = 4 * 9;

function linkedTo(draft: ScanReviewDraft, course: CourseDto): ScanReviewDraft {
  const picked = reviewCourseFrom(courseSummaryFrom(toCourseSummary(course)));
  if ("error" in picked) throw new Error(picked.error);
  return { ...draft, course: picked.course };
}

describe("a nine moved to the other nine", () => {
  const front = (card: typeof nineCard) => reviewFromScan(card, "2026-10-15", 9);
  const sentOn = (draft: ScanReviewDraft) => saveRequestFrom("user-1", draft);

  it("carries the scores but not the pars, stroke indexes or yards when the card printed 18 holes", () => {
    const back = withNine(front(nineOfEighteenCard), "back");
    const sent = sentOn(back);
    expect(sent.hole_scores.map((score) => score.hole_number)).toEqual(BACK_HOLES);
    expect(sent.hole_scores.map((score) => score.strokes)).toEqual(nineCard.round.hole_scores.map((score) => score.strokes));
    expect(factsOn(sent, BACK_HOLES)).toEqual([]);
    const shown = reviewedRound(back, null);
    expect(shown.holes.map((hole) => [hole.par, hole.handicap, hole.yardage])).toEqual(BACK_HOLES.map(() => [null, null, null]));
    expect(shown.par).toBeNull();
  });

  it("still sends the nine that was played its own pars, stroke indexes and yards", () => {
    expect(factsOn(sentOn(front(nineOfEighteenCard)), FRONT_HOLES)).toHaveLength(NINE_FACTS);
  });

  it("keeps the card's pars, stroke indexes and yards as the played nine's when the card printed one nine", () => {
    const sent = sentOn(withNine(front(nineCardWithTee), "back"));
    expect(factsOn(sent, BACK_HOLES)).toHaveLength(NINE_FACTS);
    expect(sent.course_holes?.map((hole) => hole.par)).toEqual(nineCard.round.course!.holes.map((hole) => hole.par));
    expect(sent.tee_yardages).toEqual(Object.fromEntries(Object.entries(NINE_YARDS).map(([hole, yards]) => [Number(hole) + 9, yards])));
  });

  it("follows the picked course's hole count over the card's", () => {
    const eighteenOnNineHoleCourse = withNine(linkedTo(front(nineOfEighteenCard), muniNineCourse), "back");
    expect(factsOn(sentOn(eighteenOnNineHoleCourse), BACK_HOLES)).toHaveLength(NINE_FACTS);
    const nineOnEighteenHoleCourse = withNine(linkedTo(front(nineCardWithTee), frontNineOnlyCourse), "back");
    expect(factsOn(sentOn(nineOnEighteenHoleCourse), BACK_HOLES)).toEqual([]);
  });

  it("is the same whether the nine is switched before the course is picked or after", () => {
    for (const course of [frontNineOnlyCourse, backNineOnlyCourse]) {
      const switchedFirst = linkedTo(withNine(front(nineCardWithTee), "back"), course);
      const pickedFirst = withNine(linkedTo(front(nineCardWithTee), course), "back");
      expect(sentOn(switchedFirst)).toEqual(sentOn(pickedFirst));
      expect(factsOn(sentOn(switchedFirst), BACK_HOLES)).toEqual([]);
      expect(reviewedRound(switchedFirst, course)).toEqual(reviewedRound(pickedFirst, course));
    }
  });

  it("shows the same pars and yards in the preview as it sends", () => {
    const back = withNine(linkedTo(front(nineCardWithTee), frontNineOnlyCourse), "back");
    const shown = reviewedRound(back, frontNineOnlyCourse);
    expect(shown.holes.map((hole) => [hole.par, hole.handicap, hole.yardage])).toEqual(BACK_HOLES.map(() => [null, null, null]));
    expect(factsOn(sentOn(back), BACK_HOLES)).toEqual([]);
  });

  it("gives the facts back when the course is changed or removed, and never copies them to the other nine", () => {
    const picked = withNine(linkedTo(front(nineCardWithTee), frontNineOnlyCourse), "back");
    const removed = { ...picked, course: { status: "picking" as const, name: null } };
    expect(factsOn(sentOn(removed), BACK_HOLES)).toHaveLength(NINE_FACTS);
    expect(factsOn(sentOn(linkedTo(removed, pebbleBeachCourse)), BACK_HOLES)).toEqual([]);
    expect(factsOn(sentOn(linkedTo(removed, muniNineCourse)), BACK_HOLES)).toHaveLength(NINE_FACTS);
  });

  it("returns to the front nine with nothing lost and nothing copied, whichever way it went", () => {
    const original = sentOn(front(nineOfEighteenCard));
    const there = withNine(front(nineOfEighteenCard), "back");
    expect(sentOn(withNine(there, "front"))).toEqual(original);
    const linked = linkedTo(front(nineCardWithTee), frontNineOnlyCourse);
    const roundTrip = withNine(withNine(linked, "back"), "front");
    expect(sentOn(roundTrip)).toEqual(sentOn(linked));
    expect(factsOn(sentOn(roundTrip), BACK_HOLES)).toEqual([]);
  });

  it("is judged by the picked course on a provider's course too", () => {
    const external = reviewCourseFrom({ ...pebbleBeachSummary, id: "external:9", source: "external", externalId: "ext-9", holeCount: 18 });
    if ("error" in external) throw new Error(external.error);
    const back = withNine({ ...front(nineCardWithTee), course: external.course }, "back");
    expect(factsOn(sentOn(back), BACK_HOLES)).toEqual([]);
  });

  it("turns a back nine on a nine-hole course into its front nine, still carrying the card's facts", () => {
    const linked = linkedTo(withNine(front(nineCardWithTee), "back"), muniNineCourse);
    const asNine = onNineHoleLayout(linked);
    expect(asNine.nine).toBe("front");
    expect(factsOn(sentOn(asNine), FRONT_HOLES)).toHaveLength(NINE_FACTS);
  });
});

describe("a card read by hand at a course with one nine known", () => {
  const byHand = (course: CourseDto, holes: 9 | 18) =>
    reviewFromSetup({ course: { id: course.id, name: course.name! }, teeBox: "", date: "2026-10-01", holes }, course);
  const numbers = (draft: ScanReviewDraft) => draft.scan.round.hole_scores.map((score) => score.hole_number);

  it("has 18 rows for 18 holes, with pars only where the course has them", () => {
    for (const [course, known] of [[frontNineOnlyCourse, FRONT_HOLES], [backNineOnlyCourse, BACK_HOLES]] as const) {
      const draft = byHand(course, 18);
      expect(numbers(draft)).toEqual([...FRONT_HOLES, ...BACK_HOLES]);
      expect(draft.scan.round.course?.holes.filter((hole) => hole.par != null).map((hole) => hole.number)).toEqual(known);
      expect(draft.nine).toBeNull();
    }
  });

  it("has nine rows for a nine, even where the other nine is the known one", () => {
    expect(numbers(byHand(backNineOnlyCourse, 9))).toEqual(FRONT_HOLES);
    expect(numbers(byHand(frontNineOnlyCourse, 9))).toEqual(FRONT_HOLES);
  });

  it("has nine rows for a nine-hole course", () => {
    expect(numbers(byHand(muniNineCourse, 18))).toEqual(FRONT_HOLES);
  });

  it("never sends the front nine's pars or yards as the back nine's", () => {
    const course = frontNineOnlyCourse;
    const back = withNine(byHand(course, 9), "back");
    const sent = saveRequestFrom("user-1", back);
    expect(sent.hole_scores.map((score) => score.hole_number)).toEqual(BACK_HOLES);
    expect(factsOn(sent, BACK_HOLES)).toEqual([]);
    expect(reviewedRound(back, course).holes.map((hole) => hole.par)).toEqual(BACK_HOLES.map(() => null));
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

describe("cardPhotos", () => {
  it("numbers two photos, and keeps the number when only one can be shown", () => {
    expect(cardPhotos(["a"])).toEqual([{ url: "a", label: "Your scorecard" }]);
    expect(cardPhotos([null])).toEqual([]);
    expect(cardPhotos(["a", "b"]).map(({ label }) => label)).toEqual(["Your scorecard, 1 of 2", "Your scorecard, 2 of 2"]);
    expect(cardPhotos([null, "b"])).toEqual([{ url: "b", label: "Your scorecard, 2 of 2" }]);
  });
});

describe("scanFailure", () => {
  it("doesn't say the title twice when the message opens with it", () => {
    expect(scanFailure("Couldn't read this card. Try a flatter, brighter photo.", [])).toEqual({
      title: "Couldn't read this card.",
      detail: "Try a flatter, brighter photo.",
    });
  });

  it("keeps the server's own reason whole under the title", () => {
    expect(scanFailure("No player row named Tucker.", []).detail).toBe("No player row named Tucker.");
  });

  const refused = (card: Parameters<typeof unreadCardReply>[0]) => {
    const { detail, failure } = unreadCardReply(card);
    return scanFailure(detail, photoFailuresOf(new ScanFailedError(detail, { ...failure, http_status: 422 }))).title;
  };

  it("names the photo, says neither could be read, or says they couldn't be read together", () => {
    expect(refused(SECOND_PHOTO_UNREAD)).toBe("Couldn't read photo 2.");
    expect(refused(NEITHER_PHOTO_READ)).toBe("Couldn't read either photo.");
    expect(refused({ reason: "HOLES_NOT_READ", holes: [3, 12], photos: [1, 2] })).toBe("Couldn't read either photo.");
    for (const pair of PHOTOS_THAT_DONT_PAIR) expect(refused(pair)).toBe("Couldn't read these photos together.");
  });

  it("doesn't say the photos don't go together when only the golfer's name is wrong", () => {
    for (const reason of ["PLAYER_NAME_NOT_FOUND", "DIFFERENT_NAME_ON_SCORES", "UNREADABLE_SCORE_ROWS"] as const) {
      expect(refused({ reason, holes: [], photos: [1, 2] })).toBe("Couldn't read this card.");
    }
  });

  const ownRead = (photo: 1 | 2, message: string): PhotoFailure => ({
    photo, message, about: "photo", failure: { category: "http_error", stage: "unknown", http_status: 422 },
  });

  it("gives each photo its own reason, and a shared one once", () => {
    const flat = "Couldn't read this card. Try a flatter, brighter photo.";
    expect(scanFailure(flat, [ownRead(1, flat), ownRead(2, flat)])).toEqual({
      title: "Couldn't read either photo.", detail: "Try a flatter, brighter photo.",
    });
    expect(scanFailure(flat, [ownRead(1, flat), ownRead(2, "Too large.")]).detail).toBe(
      "Photo 1: Try a flatter, brighter photo. Photo 2: Too large.",
    );
  });
});

describe("the course's holes", () => {
  const today = "2026-10-15";
  const front = reviewFromScan(nineCard, today, 9);
  const eighteenOnCard = reviewFromScan(nineOfEighteenCard, today, 9);
  const external = (holeCount: number) => {
    const picked = reviewCourseFrom({ ...pebbleBeachSummary, id: "external:9", source: "external", externalId: "ext-9", holeCount });
    if ("error" in picked) throw new Error(picked.error);
    return { ...front, course: picked.course };
  };
  const sentFor = (current: ScanReviewDraft) => saveRequestFrom("user-1", current).course_total_holes;

  it("is asked for a front nine at a course that isn't saved, with 18 chosen and nothing sent", () => {
    expect(front.courseHoles).toBe(18);
    expect(asksCourseHoles(front)).toBe(true);
    expect(saveRequestFrom("user-1", front)).not.toHaveProperty("course_total_holes");
  });

  it("is asked by hand after changing from a saved 18-hole course to a new one", () => {
    const setup = { course: { id: pebbleBeachCourse.id, name: "Pebble Beach" }, teeBox: "", date: today, holes: 9 as const };
    const saved = reviewFromSetup(setup, pebbleBeachCourse);
    expect(asksCourseHoles(saved)).toBe(false);
    const changed: ScanReviewDraft = { ...saved, course: { status: "named", name: "Muni Nine" } };
    expect(asksCourseHoles(changed)).toBe(true);
    expect(saveRequestFrom("user-1", changed)).not.toHaveProperty("course_total_holes");
    expect(sentFor(withCourseHoles(changed, 9))).toBe(9);
  });

  it("is asked under a typed name, and by hand", () => {
    expect(asksCourseHoles({ ...front, course: { status: "named", name: "Muni Nine" } })).toBe(true);
    const byHand = reviewFromSetup({ course: { id: null, name: "Muni Nine" }, teeBox: "", date: today, holes: 9 }, null);
    expect(asksCourseHoles(byHand)).toBe(true);
    expect(sentFor(withCourseHoles(byHand, 9))).toBe(9);
  });

  it("sends 9 only once the golfer changed it to 9, and nothing when they change it back", () => {
    const nine = withCourseHoles(front, 9);
    expect(sentFor(nine)).toBe(9);
    expect(saveRequestFrom("user-1", withCourseHoles(nine, 18))).not.toHaveProperty("course_total_holes");
  });

  it("is not asked for a card that shows 18 holes, and sends 18", () => {
    expect(asksCourseHoles(eighteenOnCard)).toBe(false);
    expect(sentFor(eighteenOnCard)).toBe(18);
    expect(sentFor(withCourseHoles(eighteenOnCard, 9))).toBe(18);
  });

  it("is not asked for a back nine or an 18-hole round, and is not sent", () => {
    const back = withNine(withCourseHoles(front, 9), "back");
    expect(asksCourseHoles(back)).toBe(false);
    expect(saveRequestFrom("user-1", back)).not.toHaveProperty("course_total_holes");
    expect(asksCourseHoles(draft)).toBe(false);
    expect(saveRequestFrom("user-1", withCourseHoles(draft, 9))).not.toHaveProperty("course_total_holes");
    expect(saveRequestFrom("user-1", withNine(eighteenOnCard, "back"))).not.toHaveProperty("course_total_holes");
  });

  it("is asked again when the front nine comes back", () => {
    const back = withNine(withCourseHoles(front, 9), "back");
    expect(sentFor(withNine(back, "front"))).toBe(9);
    expect(asksCourseHoles(withNine(back, "front"))).toBe(true);
  });

  it("is not asked, and not sent, for a saved course", () => {
    const saved = reviewCourseFrom(pebbleBeachSummary);
    if ("error" in saved) throw new Error(saved.error);
    const linked = withCourseHoles({ ...front, course: saved.course }, 9);
    expect(asksCourseHoles(linked)).toBe(false);
    expect(saveRequestFrom("user-1", linked)).not.toHaveProperty("course_total_holes");
    expect(saveRequestFrom("user-1", { ...withCourseHoles(eighteenOnCard, 9), course: saved.course })).not.toHaveProperty(
      "course_total_holes",
    );
  });

  it("is asked for a provider's course that comes with no hole count, and sent like any new course", () => {
    expect(asksCourseHoles(external(0))).toBe(true);
    expect(sentFor(withCourseHoles(external(0), 9))).toBe(9);
  });

  it("is not asked, and not sent, for a provider's course that comes with a hole count", () => {
    for (const count of [9, 18]) {
      const known = withCourseHoles(external(count), 9);
      expect(asksCourseHoles(known)).toBe(false);
      expect(saveRequestFrom("user-1", known)).not.toHaveProperty("course_total_holes");
    }
  });
});
