import { describe, expect, it } from "vitest";
import {
  GAP_HOLE,
  gappedCard,
  scannedCard,
  SCORE_ONLY_HOLE,
  shotsCard,
  UNSURE_HOLES,
  unsureCard,
  unsureNineCard,
  WORKED_OUT_HOLES,
  workedOutCard,
} from "@/testing/fixtures/scan";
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
  holesToFill,
  nameRowOf,
  notesToCheck,
  notesWithGaps,
  playedNineOf,
  scanOnNine,
  rowsRecordedIn,
  recordedRowsFrom,
  scanStepAt,
  strokesToCheck,
  type CardRow,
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

  it("drops a hole once the golfer types a score into it, or the putts that fill it in, but not for a cleared cell", () => {
    expect(strokesToCheck(unsureCard, { 4: { strokes: 5 } })).toEqual([11]);
    expect(strokesToCheck(unsureCard, { 4: { putts: 2 } })).toEqual([11]);
    expect(strokesToCheck(unsureCard, { 4: { putts: null }, 11: { strokes: null } })).toEqual(UNSURE_HOLES);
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
    expect(holesNoted(scanOnNine(unsureCard, "front", null))).toEqual([2, 4]);
    expect(holesNoted(scanOnNine(unsureCard, "back", null))).toEqual([11]);
    expect(holesNoted(scanOnNine(unsureNineCard, "back", null))).toEqual([null, 11, 13]);
  });

  it("keeps a nine's own course handicap, and drops an eighteen's when it is cut to a nine", () => {
    const rated = (scan: ScanDto): ScanDto => ({
      ...scan,
      round: {
        ...scan.round,
        course: { ...scan.round.course!, tees: [{ color: "Blue", hole_yardages: {}, slope_rating: 113, course_rating: 72, course_handicap: 14 }] },
      },
    });
    const handicapOn = (scan: ScanDto) => scanOnNine(rated(scan), "front", null).round.course!.tees[0].course_handicap;
    expect(handicapOn(unsureCard)).toBeNull();
    expect(handicapOn(unsureNineCard)).toBe(14);
  });

  it("has nothing to say for a reply from a server without reasons", () => {
    const { round, confidence, fields_needing_review } = unsureNineCard;
    const old = { round, confidence, fields_needing_review } as ScanDto;
    expect(notesToCheck(old)).toEqual([]);
    expect(notesToCheck(scanOnNine(old, "back", null))).toEqual([]);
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


const ALL_ROWS: readonly CardRow[] = ["score", "putts", "shots"];
const SCORE_AND_PUTTS: readonly CardRow[] = ["score", "putts"];

const holeOf = (strokes: number | null, putts: number | null, shots: number | null): ScannedHoleScoreDto => ({
  ...shotsCard.round.hole_scores[0],
  strokes,
  putts,
  shots_to_green: shots,
});

const cardWith = (...holes: ScannedHoleScoreDto[]): ScanDto => ({
  ...shotsCard,
  round: { ...shotsCard.round, hole_scores: holes.map((hole, i) => ({ ...hole, hole_number: i + 1 })) },
});

const messageFor = (hole: ScannedHoleScoreDto, recorded: readonly CardRow[], edit: HoleEdits[number] = {}) =>
  holesToFill(cardWith(hole), { 1: edit }, recorded).map(({ message }) => message);

describe("a hole that is half filled", () => {
  it("is fine when there is nothing on it", () => {
    expect(messageFor(holeOf(null, null, null), ALL_ROWS)).toEqual([]);
  });

  it("is fine with a score and one of shots to green and putts", () => {
    expect(messageFor(holeOf(5, 2, null), ALL_ROWS)).toEqual([]);
    expect(messageFor(holeOf(5, null, 3), ALL_ROWS)).toEqual([]);
    expect(messageFor(holeOf(5, 2, 3), ALL_ROWS)).toEqual([]);
  });

  it("asks for the putts when there are only shots to green", () => {
    expect(messageFor(holeOf(null, null, 3), ALL_ROWS)).toEqual(["add the putts."]);
  });

  it("asks for the shots to green when there are only putts, and the card records them", () => {
    expect(messageFor(holeOf(null, 2, null), ALL_ROWS)).toEqual(["add the shots to green."]);
  });

  it("asks for the score when there are only putts and the card records no shots", () => {
    expect(messageFor(holeOf(null, 2, null), SCORE_AND_PUTTS)).toEqual(["add the score."]);
  });

  it("asks for the shots to green and putts when there is only a score, and the card records all three", () => {
    expect(messageFor(holeOf(5, null, null), ALL_ROWS)).toEqual(["add the shots to green and putts."]);
  });

  it("lets a score stand alone when the card does not record all three rows", () => {
    expect(messageFor(holeOf(5, null, null), SCORE_AND_PUTTS)).toEqual([]);
    expect(messageFor(holeOf(5, null, null), ["score"])).toEqual([]);
  });

  it("counts zero putts as a value, not a blank", () => {
    expect(messageFor(holeOf(null, 0, null), ALL_ROWS)).toEqual(["add the shots to green."]);
    expect(messageFor(holeOf(null, 0, null), SCORE_AND_PUTTS)).toEqual(["add the score."]);
    expect(messageFor(holeOf(5, 0, null), ALL_ROWS)).toEqual([]);
  });

  it("asks for the score when shots to green and putts have none and none can be worked out", () => {
    expect(messageFor(holeOf(null, 2, 3), ALL_ROWS)).toEqual(["add the score."]);
  });

  it("says one thing about a hole, in hole order, only for the holes that need it", () => {
    const card = cardWith(holeOf(null, 2, null), holeOf(5, 2, 3), holeOf(null, null, 3));
    expect(holesToFill(card, {}, ALL_ROWS)).toEqual([
      { hole: 1, message: "add the shots to green." },
      { hole: 3, message: "add the putts." },
    ]);
  });

  it("reads the hole as the golfer left it: typed values fill it, and a cleared hole is blank", () => {
    expect(messageFor(holeOf(5, null, null), ALL_ROWS, { shots: 3 })).toEqual([]);
    expect(messageFor(holeOf(null, null, null), ALL_ROWS, { shots: 3, putts: 2 })).toEqual([]);
    expect(messageFor(holeOf(5, 2, 3), ALL_ROWS, { strokes: null, putts: null, shots: null })).toEqual([]);
    expect(messageFor(holeOf(5, 2, 3), ALL_ROWS, { strokes: null })).toEqual(["add the score."]);
    expect(messageFor(holeOf(5, 2, 3), ALL_ROWS, { putts: null, shots: null })).toEqual([
      "add the shots to green and putts.",
    ]);
  });

  it("follows the nine the golfer plays, as the other reasons do", () => {
    const gaps = holesToFill(scanOnNine(gappedCard, "back", 18), {}, ALL_ROWS);
    expect(gaps).toEqual([{ hole: SCORE_ONLY_HOLE, message: "add the shots to green and putts." }]);
  });

  it("does not ask for a row the card doesn't record", () => {
    expect(messageFor(holeOf(null, null, 3), ["score", "shots"])).toEqual(["add the score."]);
    expect(messageFor(holeOf(null, null, 3), SCORE_AND_PUTTS)).toEqual([]);
    expect(messageFor(holeOf(5, 2, 3), SCORE_AND_PUTTS, { strokes: null, putts: null })).toEqual([]);
  });

  it("says what the hole needs to be saved in place of the scan's reason, so it never gets two", () => {
    const edits: HoleEdits = { [GAP_HOLE]: { putts: 2 } };
    const gaps = holesToFill(gappedCard, edits, ALL_ROWS);
    expect(notesToCheck(gappedCard, edits)).toEqual([{ hole: GAP_HOLE, message: REVIEW_REASONS.strokesMissing }]);
    expect(notesWithGaps(gappedCard, edits, gaps)).toEqual([
      { hole: GAP_HOLE, message: "add the shots to green." },
      { hole: SCORE_ONLY_HOLE, message: "add the shots to green and putts." },
    ]);
  });

  it("leaves a score the scan never found to the scan's reason, and asks for one the golfer cleared", () => {
    const shown = (edits: HoleEdits) => notesWithGaps(unsureCard, edits, holesToFill(unsureCard, edits, ALL_ROWS));
    expect(shown({})).toEqual(notesToCheck(unsureCard));
    expect(shown({ 11: { strokes: null } })).toContainEqual({ hole: 11, message: "add the score." });
    expect(shown({ 2: { strokes: null, putts: 1 } })).toContainEqual({ hole: 2, message: "add the score." });
    expect(shown({ 11: { strokes: null } }).filter(({ hole }) => hole === 11)).toHaveLength(1);
  });

  it("puts the gaps among the scan's reasons in hole order, the card's own note first", () => {
    const edits: HoleEdits = { 3: { strokes: null, putts: null } };
    expect(notesWithGaps(unsureNineCard, edits, holesToFill(unsureNineCard, edits, ALL_ROWS))).toEqual([
      { hole: null, message: REVIEW_REASONS.nameNotRead },
      { hole: 2, message: REVIEW_REASONS.puttsOutOfRange },
      { hole: 3, message: "add the putts." },
      { hole: 4, message: REVIEW_REASONS.strokesMissing },
    ]);
  });
});

describe("the figures on a hole the golfer filled in", () => {
  const figures = (read: ScannedHoleScoreDto, edit: HoleEdits[number], recorded: readonly CardRow[] = ALL_ROWS) =>
    holeFiguresAfter(read, edit, recorded);

  it("fills a missing score from typed shots to green and putts", () => {
    expect(figures(holeOf(null, null, null), { shots: 3, putts: 2 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
  });

  it("works the score out again when either changes", () => {
    const blank = holeOf(null, null, null);
    expect(figures(blank, { shots: 3, putts: 3 }).strokes).toBe(6);
    expect(figures(blank, { shots: 2, putts: 3 }).strokes).toBe(5);
  });

  it("fills a missing score from one typed value and the one the card gave", () => {
    expect(figures(holeOf(null, null, 3), { putts: 2 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(figures(holeOf(null, 2, null), { shots: 3 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(figures(holeOf(null, null, 3), { putts: 0 }).strokes).toBe(3);
  });

  it("does not fill a score from only one value, or from a cleared one", () => {
    expect(figures(holeOf(null, 2, 3), { putts: null }).strokes).toBeNull();
    expect(figures(holeOf(null, null, null), { shots: 3 }).strokes).toBeNull();
    expect(figures(holeOf(null, null, null), { shots: 3, putts: null }).strokes).toBeNull();
  });

  it("clears a score that comes to more than a hole can have, or to nothing", () => {
    expect(figures(holeOf(null, null, null), { shots: 8, putts: 8 }).strokes).toBeNull();
    expect(figures(holeOf(null, null, null), { shots: 8, putts: 7 }).strokes).toBe(15);
    expect(figures(holeOf(null, null, null), { shots: 0, putts: 0 }).strokes).toBeNull();
  });

  it("works the putts out from a score and shots to green, when the card records putts", () => {
    expect(figures(holeOf(5, null, null), { shots: 3 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(figures(holeOf(5, null, null), { shots: 3 }, SCORE_AND_PUTTS).putts).toBe(2);
    expect(figures(holeOf(5, null, null), { shots: 3 }, ["score", "shots"]).putts).toBeNull();
    expect(figures(holeOf(5, null, null), { shots: 3 }, ["score"]).putts).toBeNull();
  });

  it("works the shots to green out from a score and putts, when the card records them", () => {
    expect(figures(holeOf(5, null, null), { putts: 2 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 3 });
    expect(figures(holeOf(5, null, null), { putts: 2 }, SCORE_AND_PUTTS).shots_to_green).toBeNull();
    expect(figures(holeOf(null, null, null), { strokes: 5, putts: 2 })).toMatchObject({ shots_to_green: 3 });
  });

  it("redoes a value it worked out when what it came from changes", () => {
    const score = holeOf(5, null, null);
    expect(figures(score, { shots: 3 }).putts).toBe(2);
    expect(figures(score, { shots: 2 }).putts).toBe(3);
    expect(figures(score, { strokes: 6, shots: 2 }).putts).toBe(4);
  });

  it("keeps zero putts that were worked out, and typed", () => {
    expect(figures(holeOf(5, null, null), { shots: 5 }).putts).toBe(0);
    expect(figures(holeOf(5, null, 5), { putts: 0 })).toEqual({ strokes: 5, putts: 0, shots_to_green: 5 });
  });

  it("clears what it worked out when the result could not be a number of shots or putts", () => {
    expect(figures(holeOf(5, null, null), { shots: 6 }).putts).toBeNull();
    expect(figures(holeOf(15, null, null), { shots: 4 }).putts).toBeNull();
    expect(figures(holeOf(2, null, null), { putts: 2 }).shots_to_green).toBeNull();
    expect(figures(holeOf(15, null, null), { putts: 5 }).shots_to_green).toBe(10);
    expect(figures(holeOf(15, null, null), { putts: 4 }).shots_to_green).toBeNull();
  });

  it("never overwrites what the card gave or what the golfer typed", () => {
    expect(figures(holeOf(5, 2, 3), { shots: 4 })).toEqual({ strokes: 5, putts: 2, shots_to_green: 4 });
    expect(figures(holeOf(5, 2, null), { strokes: 7 })).toEqual({ strokes: 7, putts: 2, shots_to_green: 5 });
    expect(figures(holeOf(5, 1, null), { shots: 3 })).toEqual({ strokes: 5, putts: 1, shots_to_green: 3 });
    expect(figures(holeOf(null, null, null), { strokes: 4, shots: 3, putts: 2 })).toEqual({
      strokes: 4,
      putts: 2,
      shots_to_green: 3,
    });
  });

  it("leaves a cleared value cleared, whatever the other two add up to", () => {
    expect(figures(holeOf(5, 2, 3), { putts: null })).toEqual({ strokes: 5, putts: null, shots_to_green: 3 });
    expect(figures(holeOf(5, 2, 3), { shots: null })).toEqual({ strokes: 5, putts: 2, shots_to_green: null });
    expect(figures(holeOf(5, 2, 3), { strokes: null })).toEqual({ strokes: null, putts: 2, shots_to_green: 3 });
    expect(figures(holeOf(5, null, 3), { putts: null })).toEqual({ strokes: 5, putts: null, shots_to_green: 3 });
  });

  it("leaves a hole blank once every value on it is cleared, in any order", () => {
    const blank = { strokes: null, putts: null, shots_to_green: null };
    const read = holeOf(5, 2, 3);
    const order = [["strokes", "putts", "shots"], ["shots", "strokes", "putts"], ["putts", "shots", "strokes"]] as const;
    for (const cells of order) {
      const edit: HoleEdits[number] = {};
      for (const cell of cells) edit[cell] = null;
      expect(figures(read, edit)).toEqual(blank);
    }
  });

  it("does not bring a worked out value back when what it came from is cleared", () => {
    const score = holeOf(5, null, null);
    expect(figures(score, { shots: null })).toEqual({ strokes: 5, putts: null, shots_to_green: null });
    expect(figures(score, { shots: 3, strokes: null })).toEqual({ strokes: null, putts: null, shots_to_green: 3 });
    expect(figures(holeOf(null, null, null), { shots: 3, putts: 2 }).strokes).toBe(5);
    expect(figures(holeOf(null, null, null), { shots: 3, putts: null })).toEqual({
      strokes: null,
      putts: null,
      shots_to_green: 3,
    });
  });

  it("leaves a hole nobody edited as the card read it", () => {
    expect(figures(holeOf(5, null, null), {})).toEqual({ strokes: 5, putts: null, shots_to_green: null });
    expect(figures(holeOf(null, 2, 3), { gir: true })).toEqual({ strokes: null, putts: 2, shots_to_green: 3 });
  });

  it("is what the scan's own marks say when no row is said to be recorded", () => {
    expect(holeFiguresAfter(holeOf(5, null, null), { shots: 3 })).toEqual({ strokes: 5, putts: null, shots_to_green: 3 });
  });
});

describe("a score the golfer's shots to green and putts have settled", () => {
  it("is settled by both being typed, and not by one", () => {
    expect(strokesToCheck(gappedCard)).toEqual([GAP_HOLE]);
    expect(strokesToCheck(gappedCard, { [GAP_HOLE]: { shots: 3 } })).toEqual([GAP_HOLE]);
    expect(strokesToCheck(gappedCard, { [GAP_HOLE]: { putts: 2 } })).toEqual([GAP_HOLE]);
    expect(strokesToCheck(gappedCard, { [GAP_HOLE]: { shots: 3, putts: 2 } })).toEqual([]);
    expect(notesToCheck(gappedCard, { [GAP_HOLE]: { shots: 3, putts: 2 } })).toEqual([]);
  });

  it("is settled once the golfer adds the one the card was missing", () => {
    const shotsRead: ScanDto = {
      ...gappedCard,
      round: {
        ...gappedCard.round,
        hole_scores: gappedCard.round.hole_scores.map((score) =>
          score.hole_number === GAP_HOLE ? { ...score, shots_to_green: 3 } : score,
        ),
      },
    };
    expect(notesToCheck(shotsRead)).toHaveLength(1);
    expect(notesToCheck(shotsRead, { [GAP_HOLE]: { putts: 2 } })).toEqual([]);
    expect(strokesToCheck(shotsRead, { [GAP_HOLE]: { putts: 2 } })).toEqual([]);
  });

  it("is not settled by a breakdown that disagrees with the score that was read", () => {
    expect(strokesToCheck(unsureCard, { 11: { shots: 3, putts: 2 } })).toEqual(UNSURE_HOLES);
    expect(strokesToCheck(unsureCard, { 11: { shots: 4, putts: 2 } })).toEqual([4]);
  });

  it("is settled for a score the scan worked out once both are typed", () => {
    expect(strokesToCheck(workedOutCard, { 7: { shots: 4, putts: 2 } })).toEqual([3, 5]);
  });

  it("drops a shots to green reason once the shots are typed", () => {
    const shotsNote: ScanDto = {
      ...unsureCard,
      review_notes: [{ hole_number: 7, field: "shots_to_green", message: REVIEW_REASONS.shotsOutOfRange }],
    };
    expect(notesToCheck(shotsNote, { 7: { shots: 3 } })).toEqual([]);
    expect(notesToCheck(shotsNote, { 7: { shots: null } })).toHaveLength(1);
  });
});

describe("the rows a card records", () => {
  it("are the rows the scan has any value in, when the golfer didn't say", () => {
    expect(rowsRecordedIn(scannedCard)).toEqual(["score", "putts"]);
    expect(rowsRecordedIn(shotsCard)).toEqual(ALL_ROWS);
    expect(rowsRecordedIn(cardWith(holeOf(5, null, null), holeOf(4, null, null)))).toEqual(["score"]);
    expect(rowsRecordedIn(cardWith(holeOf(5, null, null), holeOf(4, null, 2)))).toEqual(["score", "shots"]);
  });

  it("are what was stored, when that makes sense", () => {
    expect(recordedRowsFrom(["score", "shots"], scannedCard)).toEqual(["score", "shots"]);
    expect(recordedRowsFrom(["shots", "score"], scannedCard)).toEqual(["score", "shots"]);
  });

  it("fall back to the scan's values for anything that can't be read", () => {
    for (const stored of [undefined, null, "putts", 3, {}, ["putts", "elbow"], [null], ["score", 4]]) {
      expect(recordedRowsFrom(stored, scannedCard)).toEqual(["score", "putts"]);
    }
  });

  it("never fail on a scan with nothing readable in its holes", () => {
    const odd = { ...scannedCard, round: { ...scannedCard.round, hole_scores: [null, {}] } } as unknown as ScanDto;
    expect(recordedRowsFrom(undefined, odd)).toEqual(["score"]);
  });
});
