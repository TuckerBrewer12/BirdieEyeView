import { describe, expect, it } from "vitest";
import { scannedCard, UNSURE_HOLES, unsureCard, unsureNineCard, WORKED_OUT_HOLES, workedOutCard } from "@/testing/fixtures/scan";
import { REVIEW_REASONS } from "@/testing/fakes/scanResponses";
import type { ScanDto, ScannedHoleScoreDto } from "@/types/api";
import type { HoleEdits } from "../round";
import {
  NO_CARD_FACTS,
  SCAN_STEPS,
  cardContext,
  confirmPlayerLabel,
  playerChoiceOf,
  cardRows,
  holeFiguresAfter,
  nameRowOf,
  notesToCheck,
  playedNineOf,
  scanOnNine,
  scanStepAt,
  strokesToCheck,
} from "../scan";

describe("strokesToCheck", () => {
  it("is empty for a card the scan read cleanly", () => {
    expect(strokesToCheck(scannedCard)).toEqual([]);
  });

  it("lists the holes whose score the scan wasn't sure of, in hole order", () => {
    expect(strokesToCheck(unsureCard)).toEqual(UNSURE_HOLES);
  });

  it("ignores putts the scan wasn't sure of", () => {
    const putts = unsureCard.confidence.hole_scores.find((hole) => hole.hole_number === 2);
    expect(putts?.fields.putts?.level).toBe("very_low");
    expect(strokesToCheck(unsureCard)).not.toContain(2);
  });

  it("counts a score read with medium confidence", () => {
    const medium: ScanDto = {
      ...scannedCard,
      confidence: {
        ...scannedCard.confidence,
        hole_scores: [
          {
            hole_number: 7,
            overall: 0.7,
            level: "medium",
            fields: {
              strokes: { final_confidence: 0.7, level: "medium", validation_flags: [] },
              putts: null,
              green_in_regulation: null,
            },
          },
        ],
      },
    };
    expect(strokesToCheck(medium)).toEqual([7]);
  });

  it("drops a hole once the golfer types a score into it, but not putts or a cleared cell", () => {
    expect(strokesToCheck(unsureCard, { 4: { strokes: 5 } })).toEqual([11]);
    expect(strokesToCheck(unsureCard, { 4: { putts: 2 }, 11: { strokes: null } })).toEqual(UNSURE_HOLES);
  });

  it("drops a hole whose corrected putts now add up to its score, and only then", () => {
    expect(strokesToCheck(unsureCard, { 11: { putts: 1 } })).toEqual([4]);
    expect(strokesToCheck(unsureCard, { 11: { putts: 3 } })).toEqual(UNSURE_HOLES);
  });
});

const holesNoted = (scan: ScanDto, edits: HoleEdits = {}) => notesToCheck(scan, edits).map((note) => note.hole);

describe("notesToCheck", () => {
  const shotsNote: ScanDto = {
    ...unsureCard,
    review_notes: [{ hole_number: 7, field: "shots_to_green", message: REVIEW_REASONS.shotsOutOfRange }],
  };

  it("gives each hole the server's reason, in hole order", () => {
    const shuffled = { ...unsureCard, review_notes: [...unsureCard.review_notes].reverse() };
    expect(notesToCheck(shuffled)).toEqual([
      { hole: 2, message: REVIEW_REASONS.puttsOutOfRange },
      { hole: 4, message: REVIEW_REASONS.strokesMissing },
      { hole: 11, message: REVIEW_REASONS.breakdownConflict },
    ]);
    expect(notesToCheck(scannedCard)).toEqual([]);
  });

  it("keeps a score's reason exactly as long as its ring", () => {
    const corrections: HoleEdits[] = [
      { 4: { strokes: 5 } }, { 4: { strokes: null } }, { 4: { putts: 1 } }, { 11: { putts: 1 } }, { 11: { putts: 3 } },
      { 11: { strokes: null, putts: 1 } },
    ];
    for (const edits of corrections) {
      expect(holesNoted(unsureCard, edits).filter((hole) => hole !== 2)).toEqual(strokesToCheck(unsureCard, edits));
    }
  });

  it("keeps the reason and the ring on a score the golfer cleared, whatever the putts add up to", () => {
    for (const putts of [0, 1, 2, 3]) {
      const edits: HoleEdits = { 11: { strokes: null, putts } };
      expect(strokesToCheck(unsureCard, edits)).toContain(11);
      expect(holesNoted(unsureCard, edits)).toContain(11);
    }
  });

  it("drops a putts reason once putts are typed, not for a new score or cleared putts", () => {
    expect(holesNoted(unsureCard, { 2: { putts: 0 } })).toEqual([4, 11]);
    expect(holesNoted(unsureCard, { 2: { strokes: 5 } })).toEqual([2, 4, 11]);
    expect(holesNoted(unsureCard, { 2: { putts: null } })).toEqual([2, 4, 11]);
  });

  it("drops a shots to green reason once anything on that hole is corrected", () => {
    expect(holesNoted(shotsNote)).toEqual([7]);
    for (const edit of [{ strokes: 5 }, { putts: 1 }, { gir: false }]) expect(holesNoted(shotsNote, { 7: edit })).toEqual([]);
    expect(holesNoted(shotsNote, { 8: { strokes: 5 } })).toEqual([7]);
  });

  it("keeps the name note through every correction, first", () => {
    expect(notesToCheck(unsureNineCard, { 2: { putts: 1 }, 4: { strokes: 5 } })).toEqual([
      { hole: null, message: REVIEW_REASONS.nameNotRead },
    ]);
    expect(holesNoted(unsureNineCard)).toEqual([null, 2, 4]);
  });

  it("follows the nine: only its own holes, renumbered when a nine moves", () => {
    expect(holesNoted(scanOnNine(unsureCard, "front"))).toEqual([2, 4]);
    expect(holesNoted(scanOnNine(unsureCard, "back"))).toEqual([11]);
    expect(holesNoted(scanOnNine(unsureNineCard, "back"))).toEqual([null, 11, 13]);
  });

  it("keeps a nine's own course handicap, and drops an eighteen's when it is cut to a nine", () => {
    const rated = (scan: ScanDto): ScanDto => ({
      ...scan,
      round: {
        ...scan.round,
        course: { ...scan.round.course!, tees: [{ color: "Blue", hole_yardages: {}, slope_rating: 113, course_rating: 72, course_handicap: 14 }] },
      },
    });
    const handicapOn = (scan: ScanDto) => scanOnNine(rated(scan), "front").round.course!.tees[0].course_handicap;
    expect(handicapOn(unsureCard)).toBeNull();
    expect(handicapOn(unsureNineCard)).toBe(14);
  });

  it("has nothing to say for a reply from a server without reasons", () => {
    const { round, confidence, fields_needing_review } = unsureNineCard;
    const old = { round, confidence, fields_needing_review } as ScanDto;
    expect(notesToCheck(old)).toEqual([]);
    expect(notesToCheck(scanOnNine(old, "back"))).toEqual([]);
  });
});

describe("scanStepAt", () => {
  it("words each step of reading a card, and holds on the last", () => {
    expect(scanStepAt(0)).toEqual({ label: "Finding the course…", phase: 0 });
    expect(scanStepAt(2)).toEqual({ label: "Reading scores…", phase: 2 });
    expect(scanStepAt(9)).toEqual({ label: SCAN_STEPS.at(-1), phase: SCAN_STEPS.length - 1 });
  });
});

describe("playerChoiceOf", () => {
  it("starts on the player nearest the top of the card, whatever order the options come in", () => {
    const second = { player: 2, holes: [] };
    const first = { player: 1, holes: [] };

    expect(playerChoiceOf([second, first])).toEqual({ players: [second, first], selected: 1 });
    expect(confirmPlayerLabel(1)).toBe("Use Player 1");
  });
});

describe("cardContext", () => {
  it("says only that there are no putts, for a card the golfer said nothing about", () => {
    expect(cardContext(NO_CARD_FACTS)).toBe("no putts recorded");
  });

  it("says which player the golfer picked, last, in the words the scan reads", () => {
    expect(cardContext({ ...NO_CARD_FACTS, name: "G", holes: 9 }, 2)).toBe(
      "my name is G. no putts recorded. 9 holes played. I am player 2",
    );
    expect(cardContext(NO_CARD_FACTS, null)).toBe("no putts recorded");
  });

  it("names the golfer's row, the scores to par, and the rows the card has", () => {
    expect(cardContext({ ...NO_CARD_FACTS, name: " Tucker ", writtenAs: "toPar", putts: true, shotsToGreen: true })).toBe(
      "my name is Tucker. scores written to par. name on score row. row order: score, putts, shots to green",
    );
  });

  it("keeps the golfer's row order and name row, leaving out rows the card doesn't have", () => {
    const facts = {
      ...NO_CARD_FACTS,
      putts: true,
      rowOrder: ["shots", "putts", "score"] as const,
      nameRow: "putts" as const,
    };
    expect(cardContext(facts)).toBe("name on putts row. row order: putts, score");
  });

  it("says a nine was played, in the words the scan reads", () => {
    const frontNineCard = {
      ...NO_CARD_FACTS,
      holes: 9 as const,
      writtenAs: "toPar" as const,
      putts: true,
      shotsToGreen: true,
      rowOrder: ["shots", "putts", "score"] as const,
      nameRow: "shots" as const,
    };
    expect(cardContext(frontNineCard)).toBe(
      "scores written to par. 9 holes played. name on shots to green row. row order: shots to green, putts, score",
    );
  });

  it("puts the name on the score row when its row isn't on the card", () => {
    expect(cardContext({ ...NO_CARD_FACTS, putts: true, nameRow: "shots" })).toBe(
      "name on score row. row order: score, putts",
    );
  });
});

describe("playedNineOf", () => {
  const front = [1, 2, 3, 4, 5, 6, 7, 8, 9];
  const back = [10, 11, 12, 13, 14, 15, 16, 17, 18];

  it("is the nine the scan's holes are on, and no nine for eighteen", () => {
    expect(playedNineOf(9, back)).toBe("back");
    expect(playedNineOf(9, front)).toBe("front");
    expect(playedNineOf(18, back)).toBeNull();
  });

  it("starts on the front nine when the scan can't say which nine was played", () => {
    expect(playedNineOf(9)).toBe("front");
    expect(playedNineOf(9, [...front, ...back])).toBe("front");
  });
});

describe("cardRows", () => {
  it("puts a row turned on after the others were ordered last", () => {
    const facts = { ...NO_CARD_FACTS, putts: true, shotsToGreen: true, rowOrder: ["putts", "score"] as const };
    expect(cardRows(facts)).toEqual(["putts", "score", "shots"]);
  });
});

describe("nameRowOf", () => {
  const facts = {
    ...NO_CARD_FACTS,
    putts: true,
    shotsToGreen: false,
    rowOrder: ["putts", "score", "shots"] as const,
    nameRow: "shots" as const,
  };

  it("is the score row when the name's row is off the card, not the first row", () => {
    expect(nameRowOf(facts)).toBe("score");
  });

  it("is what the note says", () => {
    expect(cardContext(facts)).toContain("name on score row");
  });

  it("keeps the golfer's row while the card has it", () => {
    expect(nameRowOf({ ...facts, nameRow: "putts" })).toBe("putts");
  });
});


describe("a value the scan worked out", () => {
  const hole = (number: number): ScannedHoleScoreDto => workedOutCard.round.hole_scores[number - 1];
  const figures = (number: number, edit: HoleEdits[number]) => holeFiguresAfter(hole(number), edit);

  it("keeps the hole ringed, as every score the scan wasn't sure of", () => {
    expect(strokesToCheck(workedOutCard)).toEqual(WORKED_OUT_HOLES);
  });

  it("is never proof of a score: putts that add up to a worked out score or shots don't settle the hole", () => {
    expect(strokesToCheck(workedOutCard, { 7: { putts: 2 } })).toContain(7);
    expect(strokesToCheck(workedOutCard, { 5: { putts: 2 } })).toContain(5);
    expect(holesNoted(workedOutCard, { 7: { putts: 2 }, 5: { putts: 2 } })).toEqual([3, 5, 7]);
  });

  it("is settled by what the golfer types: the score, or the putts it was worked out from the rest of", () => {
    expect(strokesToCheck(workedOutCard, { 7: { strokes: 6 } })).toEqual([3, 5]);
    expect(strokesToCheck(workedOutCard, { 3: { putts: 2 } })).toEqual([5, 7]);
    expect(strokesToCheck(workedOutCard, { 3: { putts: 1 } })).toEqual([3, 5, 7]);
  });

  it("changes the putts and shots worked out from a score when that score is corrected", () => {
    expect(figures(3, { strokes: 4 })).toEqual({ strokes: 4, putts: 3, shots_to_green: 1 });
    expect(figures(5, { strokes: 5 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
  });

  it("keeps a worked out zero for putts, because zero is a value", () => {
    expect(figures(3, { strokes: 1 })).toEqual({ strokes: 1, putts: 0, shots_to_green: 1 });
  });

  it("clears them when the corrected score leaves no possible value, or the score is cleared", () => {
    expect(figures(3, { strokes: null })).toMatchObject({ strokes: null, putts: null, shots_to_green: 1 });
    expect(figures(5, { strokes: null })).toMatchObject({ strokes: null, putts: 2, shots_to_green: null });
    expect(figures(3, { strokes: 0 })).toMatchObject({ putts: null });
    expect(figures(5, { strokes: 2 })).toMatchObject({ putts: 2, shots_to_green: null });
  });

  it("works the shots out again from putts the golfer typed, and the score from them too", () => {
    expect(figures(5, { putts: 1 })).toEqual({ strokes: 3, putts: 1, shots_to_green: 2 });
    expect(figures(7, { putts: 3 })).toEqual({ strokes: 7, putts: 3, shots_to_green: 4 });
    expect(figures(7, { putts: null })).toEqual({ strokes: null, putts: null, shots_to_green: 4 });
  });

  it("clears a worked out score that comes to more than a hole can have", () => {
    const high = { ...hole(7), strokes: 14, putts: 6, shots_to_green: 8 };
    expect(holeFiguresAfter(high, { putts: 7 })).toEqual({ strokes: 15, putts: 7, shots_to_green: 8 });
    expect(holeFiguresAfter(high, { putts: 8 })).toEqual({ strokes: null, putts: 8, shots_to_green: 8 });
  });

  it("never overwrites what was read or what the golfer typed", () => {
    expect(figures(3, { strokes: 4, putts: 1 })).toEqual({ strokes: 4, putts: 1, shots_to_green: 1 });
    expect(figures(7, { strokes: 9 })).toEqual({ strokes: 9, putts: 2, shots_to_green: 4 });
    expect(figures(5, { strokes: 4, putts: 3 })).toEqual({ strokes: 4, putts: 3, shots_to_green: 1 });
    expect(holeFiguresAfter(scannedCard.round.hole_scores[0], { strokes: 9 })).toEqual({
      strokes: 9,
      putts: 2,
      shots_to_green: null,
    });
  });

  it("is untouched by a hole nobody edited, or an edit that has nothing to do with it", () => {
    expect(figures(3, {})).toEqual({ strokes: 3, putts: 2, shots_to_green: 1 });
    expect(figures(5, { gir: true })).toEqual({ strokes: 3, putts: 2, shots_to_green: 1 });
  });

  it("is read as nothing worked out by a scan stored before the scan said so", () => {
    const stored = { ...hole(3), calculated: undefined } as unknown as ScannedHoleScoreDto;
    expect(holeFiguresAfter(stored, { strokes: 4 })).toEqual({ strokes: 4, putts: 2, shots_to_green: 1 });
  });
});
