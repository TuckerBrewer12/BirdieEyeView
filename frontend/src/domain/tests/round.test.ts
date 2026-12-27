import { describe, expect, it } from "vitest";
import { courseResponse } from "@/testing/fakes/courseResponses";
import { roundResponse } from "@/testing/fakes/roundResponses";
import {
  halfMoonBayCourse,
  halfMoonBayRound,
  overParRound,
  pebbleBeachCourse,
  ratedHalfMoonBayRound,
  scannedRound,
} from "@/testing/fixtures/roundDetails";
import { populatedNines, populatedRounds, populatedUnfinished, storedRounds, storedUnfinished } from "@/testing/fixtures/rounds";
import { NINE_SCORE, nineCard, scannedTeeCard } from "@/testing/fixtures/scan";
import type { RoundSummaryDto } from "@/types/api";
import { Round, holesProgress } from "../round";

describe("Round.fromSummary", () => {
  it("reads the figures the server sent", () => {
    const round = Round.fromSummary(populatedRounds[0]);
    expect(round.score).toBe(78);
    expect(round.toPar).toBe(6);
    expect(round.frontNine.total).toBe(40);
    expect(round.backNine.total).toBe(38);
    expect(round.putts).toBe(32);
    expect(round.holes[0]).toEqual({ hole: 1, strokes: 5, kind: "bogey", runningToPar: 1 });
  });

  it("splits the holes into nines by hole number", () => {
    const round = Round.fromSummary(populatedRounds[0]);
    expect(round.frontNine.holes.map((h) => h.hole)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(round.backNine.holes.map((h) => h.hole)).toEqual([10, 11, 12, 13, 14, 15, 16, 17, 18]);
  });
});

describe("holesProgress", () => {
  const progress = (holesPlayed: number | null, format: 9 | 18 | null) => holesProgress({ holesPlayed, format });

  it("is how many holes have a score out of the round's holes", () => {
    expect(progress(14, 18)).toEqual({ played: 14, total: 18 });
    expect(progress(4, 9)).toEqual({ played: 4, total: 9 });
  });

  it("keeps an eighteen an eighteen when only nine of its holes were played", () => {
    expect(progress(9, 18)).toEqual({ played: 9, total: 18 });
  });

  it("is nothing once every hole has a score", () => {
    expect(progress(18, 18)).toBeNull();
    expect(progress(9, 9)).toBeNull();
  });

  it("tells no holes played from a count that is missing", () => {
    expect(progress(0, 18)).toEqual({ played: 0, total: 18 });
    expect(progress(null, 18)).toBeNull();
    expect(progress(null, 9)).toBeNull();
  });

  it("is nothing when the round's format isn't known", () => {
    expect(progress(14, null)).toBeNull();
  });
});

describe("holes played on a round list", () => {
  it("reads the count the server sent, and the round's format", () => {
    const [fourteen, nineOfEighteen, fourOfNine] = populatedUnfinished.map(Round.fromSummary);
    expect([fourteen, nineOfEighteen, fourOfNine].map(holesProgress)).toEqual([
      { played: 14, total: 18 },
      { played: 9, total: 18 },
      { played: 4, total: 9 },
    ]);
  });

  it("leaves complete rounds without progress", () => {
    for (const dto of [...populatedRounds, ...populatedNines]) expect(holesProgress(Round.fromSummary(dto))).toBeNull();
  });

  it("doesn't count the holes again when an older reply has no count", () => {
    const older = { ...populatedUnfinished[0], holes_played: undefined } as unknown as RoundSummaryDto;
    const round = Round.fromSummary(older);
    expect(round.holesPlayed).toBeNull();
    expect(holesProgress(round)).toBeNull();
  });

  it("keeps a count of zero as zero", () => {
    expect(Round.fromSummary({ ...populatedUnfinished[0], holes_played: 0 }).holesPlayed).toBe(0);
  });
});

describe("holes played on a round", () => {
  it("is out of 18 for a round and out of 9 for a nine, from the holes the round was meant to have", () => {
    const [fourteen, nineOfEighteen, fourOfNine] = storedUnfinished.map((stored) => Round.fromDto(roundResponse(stored)));
    expect([fourteen, nineOfEighteen, fourOfNine].map(holesProgress)).toEqual([
      { played: 14, total: 18 },
      { played: 9, total: 18 },
      { played: 4, total: 9 },
    ]);
  });

  it("follows the holes typed while editing", () => {
    const round = Round.fromDto(roundResponse(storedUnfinished[0]));
    const filled = Round.previewEdits(round, { 15: { strokes: 4 }, 16: { strokes: 4 }, 17: { strokes: 3 }, 18: { strokes: 5 } });
    expect(holesProgress(Round.previewEdits(round, { 15: { strokes: 4 } }))).toEqual({ played: 15, total: 18 });
    expect(holesProgress(filled)).toBeNull();
  });

  it("is out of 9 in a scan checked as a nine, and out of 18 otherwise", () => {
    expect(holesProgress(Round.fromScan(nineCard.round, "front"))).toBeNull();
    const blankNine = { ...nineCard.round, hole_scores: nineCard.round.hole_scores.map((s, i) => (i === 2 ? { ...s, strokes: null } : s)) };
    expect(holesProgress(Round.fromScan(blankNine, "front"))).toEqual({ played: 8, total: 9 });
    expect(holesProgress(Round.fromScan(blankNine))).toEqual({ played: 8, total: 18 });
  });
});

const yardsFrom = (base: number) =>
  Object.fromEntries(Array.from({ length: 18 }, (_, i) => [i + 1, base + i]));

const measuredCourse = courseResponse({
  ...halfMoonBayCourse,
  tees: [
    { ...halfMoonBayCourse.tees[0], total_yardage: null, hole_yardages: yardsFrom(300) },
    { ...halfMoonBayCourse.tees[1], total_yardage: null, hole_yardages: yardsFrom(250) },
  ],
});
const measuredRound = roundResponse({ ...storedRounds[0], course: measuredCourse, tee_box: "Blue" });

describe("Round.fromDto", () => {
  it("names an unlinked round after the card", () => {
    expect(Round.fromDto(scannedRound).course?.name).toBe("Scanned Scorecard");
    expect(Round.fromDto(halfMoonBayRound).course?.id).toBe("course-hmb");
  });

  it("reads each hole's handicap and yardage and each nine's figures", () => {
    const round = Round.fromDto(measuredRound);
    expect(round.holes[0]).toMatchObject({ handicap: 1, yardage: 300 });
    expect(round.frontNine).toMatchObject({ par: 36, toPar: 4, yards: 2736 });
    expect(round.frontNine.putts).toBe(measuredRound.nines.front.putts);
    expect(round.yards).toBe(sumOf(yardsFrom(300)));
  });
});

function sumOf(yards: Record<string, number>): number {
  return Object.values(yards).reduce((sum, y) => sum + y, 0);
}

describe("Round.previewEdits", () => {
  it("reads the round's flow as the server sent it", () => {
    const round = Round.fromDto(overParRound);
    expect(round.holes.slice(0, 7).map((hole) => hole.runningToPar)).toEqual([1, 1, 1, 2, 3, 3, 4]);
    expect(round.worstStretch).toEqual({ firstHole: 14, lastHole: 17, toPar: 5 });
  });

  it("clears the server's flow once an edit moves a hole's score", () => {
    const round = Round.fromDto(overParRound);
    expect(Round.previewEdits(round, { 1: { putts: 1 } }).worstStretch).toEqual(round.worstStretch);
    const edited = Round.previewEdits(round, { 1: { strokes: 4 } });
    expect(edited.worstStretch).toBeNull();
    expect(edited.holes.every((hole) => hole.runningToPar == null)).toBe(true);
  });

  it("reproduces the server's figures when nothing is edited", () => {
    for (const stored of storedRounds) {
      const round = Round.fromDto(roundResponse(stored));
      expect(Round.previewEdits(round, {})).toEqual(round);
    }
  });

  it("recomputes score, to-par, nines and counts from edited strokes", () => {
    const round = Round.fromDto(halfMoonBayRound);
    const preview = Round.previewEdits(round, { 1: { strokes: 4 }, 2: { strokes: null } });
    expect(preview.score).toBe(73);
    expect(preview.toPar).toBe(5);
    expect(preview.frontNine.total).toBeNull();
    expect(preview).toMatchObject({ holesPlayed: 17, courseHandicap: null, netScore: null });
    expect(preview.holes[0]).toMatchObject({ strokes: 4, toPar: 0, kind: "par" });
    expect(preview.scoreCounts.par).toBe(round.scoreCounts.par);
    expect(round.score).toBe(78);
  });

  it("nets an edited score off the server's course handicap, and marks three-putts as the server does", () => {
    const round = Round.fromDto(ratedHalfMoonBayRound);
    expect(round).toMatchObject({ holesPlayed: 18, courseHandicap: 12, netScore: 78 - 12 });
    const preview = Round.previewEdits(round, { 1: { strokes: round.holes[0].strokes! + 1, putts: 3 } });
    expect(preview).toMatchObject({ courseHandicap: 12, netScore: 79 - 12 });
    expect(preview.holes[0].threePutt).toBe(true);
  });

  it("recomputes putts and greens from edited holes", () => {
    const round = Round.fromDto(measuredRound);
    const first = round.holes[0];
    const preview = Round.previewEdits(round, { 1: { putts: first.putts! + 2, gir: !first.gir } });
    expect(preview.putts).toBe(round.putts! + 2);
    expect(preview.frontNine.putts).toBe(round.frontNine.putts! + 2);
    expect(preview.frontNine.gir).toBe(round.frontNine.gir! + (first.gir ? -1 : 1));
  });

  it("reads yardages from a tee picked while editing", () => {
    const round = Round.fromDto(measuredRound);
    const preview = Round.previewEdits(round, {}, measuredCourse, "White");
    expect(preview.holes[0].yardage).toBe(250);
    expect(preview.frontNine.yards).toBe(2286);
    expect(preview.yards).toBe(sumOf(yardsFrom(250)));
  });

  it("drops yardages when a new course has no matching tee", () => {
    const round = Round.fromDto(measuredRound);
    const preview = Round.previewEdits(round, {}, pebbleBeachCourse, "");
    expect(preview.holes[0].yardage).toBeNull();
    expect(preview.frontNine.yards).toBeNull();
    expect(preview.yards).toBeNull();
  });

  it("has no total yards while a hole of the round has no yardage", () => {
    const front = Object.fromEntries(Array.from({ length: 9 }, (_, i) => [i + 1, 380]));
    const halfKnown = courseResponse({
      ...halfMoonBayCourse,
      tees: [{ ...halfMoonBayCourse.tees[0], total_yardage: null, hole_yardages: front }],
    });
    const preview = Round.previewEdits(Round.fromDto(measuredRound), {}, halfKnown, "Blue");
    expect(preview.frontNine.yards).toBe(3420);
    expect(preview.backNine.yards).toBeNull();
    expect(preview.yards).toBeNull();
  });

  it("reads pars from a course picked while editing", () => {
    const round = Round.fromDto(scannedRound);
    const preview = Round.previewEdits(round, {}, pebbleBeachCourse);
    expect(preview.par).toBe(72);
    expect(preview.holes[0].par).toBe(4);
  });
});

describe("Round.fromScan", () => {
  it("reads a scanned card against the course and tee the scan found", () => {
    const round = Round.fromScan(scannedTeeCard);
    expect(round.holes[0]).toMatchObject({ hole: 1, par: 4, yardage: 402, strokes: 5, toPar: 1, kind: "bogey", shotsToGreen: 3 });
    expect(round.frontNine).toMatchObject({ total: 40, par: 36, toPar: 4, yards: 3412 });
    expect(round.backNine).toMatchObject({ total: 41, par: 36, toPar: 5, yards: 3444 });
    expect(round).toMatchObject({ score: 81, par: 72, toPar: 9, yards: 6856, putts: null, gir: null });
    expect(round.course?.name).toBe("Torrey Pines");
  });

  it("leaves par and to-par out when the scan found no course", () => {
    const round = Round.fromScan({ ...scannedTeeCard, course: null });
    expect(round.holes[0]).toMatchObject({ par: null, toPar: null, kind: null, yardage: null });
    expect(round).toMatchObject({ score: 81, par: null, toPar: null });
  });
});

const ninesRatedCourse = courseResponse({
  ...halfMoonBayCourse,
  tees: [
    {
      ...halfMoonBayCourse.tees[0],
      total_yardage: null,
      hole_yardages: yardsFrom(300),
      course_handicap: 14,
      front_nine_course_handicap: 7,
      back_nine_course_handicap: 8,
    },
  ],
});

describe("a nine-hole round", () => {
  it("reads a scanned nine as one nine, with no back nine to draw", () => {
    const round = Round.fromScan(nineCard.round, "front");
    expect(round.frontNine.holes.map((hole) => hole.hole)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(round.backNine.holes).toEqual([]);
    expect(round).toMatchObject({ score: NINE_SCORE, par: nineCard.round.course!.par, holesPlayed: 9 });
  });

  it("previews a scanned nine against the nine's course handicap, not the tee's eighteen", () => {
    const asRead = Round.fromScan({ ...nineCard.round, tee_box: "Blue" }, "front");
    const preview = Round.previewEdits(asRead, {}, ninesRatedCourse, "Blue");
    expect(preview).toMatchObject({ courseHandicap: 7, netScore: NINE_SCORE - 7, par: 36, yards: 2736 });
    const asEighteen = Round.previewEdits(Round.fromScan({ ...nineCard.round, tee_box: "Blue" }), {}, ninesRatedCourse, "Blue");
    expect(asEighteen.courseHandicap).toBeNull();
  });

  it("shows a scanned nine's own course handicap before a course is linked", () => {
    const scannedTee = { ...scannedTeeCard.course!.tees[0], course_handicap: 7 };
    const scanned = { ...nineCard.round, tee_box: "Blue", course: { ...nineCard.round.course!, tees: [scannedTee] } };
    expect(Round.fromScan(scanned, "front")).toMatchObject({ courseHandicap: 7, netScore: NINE_SCORE - 7 });
    expect(Round.fromScan({ ...scanned, hole_scores: [] }, "back").courseHandicap).toBeNull();
  });

  it("has no course handicap until every hole of the nine has a score", () => {
    const asRead = Round.fromScan({ ...nineCard.round, tee_box: "Blue" }, "front");
    expect(Round.previewEdits(asRead, { 4: { strokes: null } }, ninesRatedCourse, "Blue").courseHandicap).toBeNull();
  });

  it("keeps a saved nine's course handicap while it is edited", () => {
    const [eighteen] = storedRounds;
    const saved = Round.fromDto(
      roundResponse({
        ...eighteen,
        course: ninesRatedCourse,
        tee_box: "Blue",
        hole_scores: eighteen.hole_scores.slice(0, 9),
        intended_holes: [1, 2, 3, 4, 5, 6, 7, 8, 9],
      }),
    );
    expect(saved).toMatchObject({ playedNine: "front", courseHandicap: 7, par: 36 });
    expect(Round.previewEdits(saved, {}, ninesRatedCourse, "Blue")).toEqual(saved);
    const edited = Round.previewEdits(saved, { 1: { strokes: saved.holes[0].strokes! + 1 } }, ninesRatedCourse, "Blue");
    expect(edited).toMatchObject({ courseHandicap: 7, netScore: saved.score! + 1 - 7 });
  });

  it("reads a round on a nine-hole course saved without the nine chosen as that nine while it is edited", () => {
    const [eighteen] = storedRounds;
    const nineHoleCourse = courseResponse({
      ...ninesRatedCourse,
      holes: ninesRatedCourse.holes.slice(0, 9),
      tees: [{ ...ninesRatedCourse.tees[0], course_handicap: 7 }],
    });
    const saved = Round.fromDto(
      roundResponse({ ...eighteen, course: nineHoleCourse, tee_box: "Blue", hole_scores: eighteen.hole_scores.slice(0, 9) }),
    );
    expect(saved).toMatchObject({ playedNine: "front", courseHandicap: 7 });
    expect(Round.previewEdits(saved, { 1: { strokes: 3 } }, nineHoleCourse, "Blue").courseHandicap).toBe(7);
  });
});
