import type { RoundSummaryDto } from "../../types/api";
import type { StoredCourse } from "../fakes/courseResponses";
import { listRanks, summaryResponse, type StoredRound } from "../fakes/roundResponses";

const STANDARD_PAR = [4, 4, 3, 5, 4, 4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 4, 3, 5];

function listedCourse(id: string, name: string, location: string | null): StoredCourse {
  return { id, name, location, par: 72, holes: [], tees: [] };
}

interface Totals {
  putts: number;
  gir: number;
  fairways: number;
}

function played(
  round: Omit<StoredRound, "hole_scores" | "user_tee" | "course_name_played"> & {
    course_name_played?: string | null;
  },
  strokes: number[],
  totals: Totals = { putts: 32, gir: 7, fairways: 8 },
): StoredRound {
  const onePutts = strokes.length * 2 - totals.putts;
  return {
    ...round,
    course_name_played: round.course_name_played ?? null,
    user_tee: null,
    hole_scores: strokes.map((s, i) => ({
      hole_number: i + 1,
      strokes: s,
      putts: i < onePutts ? 1 : 2,
      fairway_hit: i < totals.fairways,
      green_in_regulation: i < totals.gir,
      par_played: STANDARD_PAR[i] ?? 4,
      handicap_played: null,
    })),
  };
}

const halfMoonBay = listedCourse("course-hmb", "Half Moon Bay", "Half Moon Bay, CA");

export const storedRounds: StoredRound[] = [
  played(
    { id: "round-1", course: halfMoonBay, tee_box: "Blue", date: "2026-06-15T18:00:00.000Z", notes: null },
    [5, 4, 2, 3, 6, 4, 8, 3, 5, 4, 3, 3, 6, 4, 4, 7, 3, 4],
    { putts: 32, gir: 7, fairways: 8 },
  ),
  played(
    { id: "round-2", course: halfMoonBay, tee_box: "White", date: "2026-05-02T18:00:00.000Z", notes: null },
    [4, 4, 2, 3, 3, 3, 3, 5, 9, 3, 3, 3, 4, 3, 4, 4, 4, 8],
    { putts: 30, gir: 10, fairways: 9 },
  ),
  played(
    {
      id: "round-3",
      course: listedCourse("course-blue-rock", "Blue Rock", "South Yarmouth, MA"),
      tee_box: "Blue",
      date: "2026-04-18T18:00:00.000Z",
      notes: null,
    },
    [4, 3, 2, 4, 3, 4, 8, 2, 3, 3, 3, 5, 4, 3, 3, 3, 6, 6],
    { putts: 28, gir: 12, fairways: 11 },
  ),
  played(
    {
      id: "round-4",
      course: null,
      course_name_played: "Scanned Scorecard",
      tee_box: null,
      date: "2026-03-09T18:00:00.000Z",
      notes: null,
    },
    [5, 5, 3, 3, 5, 4, 6, 3, 9, 3, 5, 4, 6, 5, 4, 7, 3, 5],
    { putts: 36, gir: 4, fairways: 5 },
  ),
];

const twilightNine: StoredCourse = {
  id: "course-twilight",
  name: "Twilight Nine",
  location: "Pacifica, CA",
  par: 36,
  holes: STANDARD_PAR.slice(0, 9).map((par, i) => ({ number: i + 1, par, handicap: i + 1 })),
  tees: [],
};

export const storedNines: StoredRound[] = [
  played(
    { id: "round-nine-1", course: twilightNine, tee_box: "White", date: "2026-06-01T18:00:00.000Z", notes: null },
    [5, 5, 4, 6, 5, 4, 5, 3, 6],
    { putts: 17, gir: 2, fairways: 2 },
  ),
  played(
    { id: "round-nine-2", course: twilightNine, tee_box: "White", date: "2026-04-25T18:00:00.000Z", notes: null },
    [4, 4, 3, 5, 5, 4, 4, 3, 6],
    { putts: 16, gir: 4, fairways: 3 },
  ),
];

function withBlanks(round: StoredRound, holes: number): StoredRound {
  const played = round.hole_scores.length;
  const blanks = Array.from({ length: holes - played }, (_, i) => ({
    hole_number: played + i + 1,
    strokes: null,
    putts: null,
    fairway_hit: null,
    green_in_regulation: null,
    par_played: STANDARD_PAR[played + i] ?? 4,
    handicap_played: null,
  }));
  return { ...round, hole_scores: [...round.hole_scores, ...blanks] };
}

export const storedUnfinished: StoredRound[] = [
  withBlanks(
    played(
      { id: "round-fourteen", course: halfMoonBay, tee_box: "Blue", date: "2026-07-04T18:00:00.000Z", notes: null },
      [5, 4, 3, 4, 6, 4, 8, 3, 5, 4, 3, 3, 6, 4],
      { putts: 24, gir: 4, fairways: 5 },
    ),
    18,
  ),
  withBlanks(
    played(
      { id: "round-nine-of-eighteen", course: halfMoonBay, tee_box: "White", date: "2026-07-03T18:00:00.000Z", notes: null },
      [4, 4, 3, 5, 4, 4, 5, 3, 5],
      { putts: 16, gir: 3, fairways: 4 },
    ),
    18,
  ),
  withBlanks(
    played(
      { id: "round-four-of-nine", course: twilightNine, tee_box: "White", date: "2026-07-02T18:00:00.000Z", notes: null },
      [5, 5, 4, 6],
      { putts: 8, gir: 1, fairways: 2 },
    ),
    9,
  ),
];

const storedRanks = listRanks(storedRounds);
export const populatedRounds: RoundSummaryDto[] = storedRounds.map((round, i) => summaryResponse(round, storedRanks[i]));
const nineRanks = listRanks(storedNines);
export const populatedNines: RoundSummaryDto[] = storedNines.map((round, i) => summaryResponse(round, nineRanks[i]));
export const populatedUnfinished: RoundSummaryDto[] = storedUnfinished.map((round) => summaryResponse(round));

export function nRounds(count: number): StoredRound[] {
  return Array.from({ length: count }, (_, i) => {
    const toPar = i - 2;
    return played(
      {
        id: `round-n-${i + 1}`,
        course: listedCourse(`course-n-${i + 1}`, `Course ${i + 1}`, "Half Moon Bay, CA"),
        tee_box: "Blue",
        date: `2026-01-${String((i % 28) + 1).padStart(2, "0")}T18:00:00.000Z`,
        notes: null,
      },
      STANDARD_PAR.map((par, hole) => (hole < Math.abs(toPar) ? par + Math.sign(toPar) : par)),
    );
  });
}

export const recordRounds: StoredRound[] = [...storedRounds, ...nRounds(6)];
