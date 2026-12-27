import type { ScanPlayer } from "../../domain/scan";
import type { FieldConfidenceDto, ScanDto, ScannedHoleScoreDto, ScannedRoundDto } from "../../types/api";
import { REVIEW_REASONS } from "../fakes/scanResponses";

export const SCANNED_COURSE_NAME = "Half Moon Bay Golf Links";

const PARS = [4, 4, 3, 5, 4, 4, 3, 5, 3, 4, 5, 4, 3, 4, 4, 5, 3, 4];
const STROKES = [5, 4, 3, 6, 3, 4, 6, 5, 3, 4, 6, 3, 3, 6, 4, 3, 7, 4];
const PUTTS = [2, 1, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 1, 2, 2, 2, 3, 2];

export const scannedCard: ScanDto = {
  round: {
    course: {
      name: SCANNED_COURSE_NAME,
      location: "Half Moon Bay, CA",
      par: PARS.reduce((total, par) => total + par, 0),
      total_holes: 18,
      holes: PARS.map((par, i) => ({ number: i + 1, par, handicap: i + 1 })),
      tees: [],
    },
    tee_box: "Blue",
    date: null,
    hole_scores: PARS.map((par, i) => ({
      hole_number: i + 1,
      strokes: STROKES[i],
      putts: PUTTS[i],
      shots_to_green: null,
      fairway_hit: null,
      green_in_regulation: STROKES[i] - PUTTS[i] <= par - 2,
      calculated: [],
    })),
    notes: null,
  },
  confidence: { overall: 1, level: "high", hole_scores: [] },
  fields_needing_review: [],
  review_notes: [],
};

export const NINE_SCORE = STROKES.slice(0, 9).reduce((total, strokes) => total + strokes, 0);

export const nineCard: ScanDto = {
  ...scannedCard,
  round: {
    ...scannedCard.round,
    course: {
      ...scannedCard.round.course!,
      par: PARS.slice(0, 9).reduce((total, par) => total + par, 0),
      total_holes: null,
      holes: scannedCard.round.course!.holes.slice(0, 9),
    },
    hole_scores: scannedCard.round.hole_scores.slice(0, 9),
  },
};

export const BACK_NINE_SCORE = STROKES.slice(9).reduce((total, strokes) => total + strokes, 0);

export const backNineCard: ScanDto = {
  ...scannedCard,
  round: {
    ...scannedCard.round,
    course: {
      ...scannedCard.round.course!,
      par: PARS.slice(9).reduce((total, par) => total + par, 0),
      total_holes: null,
      holes: scannedCard.round.course!.holes.slice(9),
    },
    hole_scores: scannedCard.round.hole_scores.slice(9),
  },
};

export const NINE_YARDS = Object.fromEntries([402, 388, 176, 521, 410, 395, 162, 540, 418].map((yards, i) => [String(i + 1), yards]));

const withBlueTee = (card: ScanDto, totalHoles: 9 | 18 | null): ScanDto => ({
  ...card,
  round: {
    ...card.round,
    course: {
      ...card.round.course!,
      total_holes: totalHoles,
      tees: [{ color: "Blue", slope_rating: null, course_rating: null, hole_yardages: NINE_YARDS, course_handicap: null }],
    },
  },
});

export const nineCardWithTee = withBlueTee(nineCard, null);

export const nineOfEighteenCard = withBlueTee(nineCard, 18);

const SECOND_PLAYER_NINE = [6, 7, 4, 6, 5, 7, 5, 4, 5];

export const SECOND_PLAYER_SCORE = SECOND_PLAYER_NINE.reduce((total, strokes) => total + strokes, 0);

export const twoGolfersNine: ScanDto[] = [
  nineCard,
  {
    ...nineCard,
    round: {
      ...nineCard.round,
      hole_scores: nineCard.round.hole_scores.map((score, i) => ({ ...score, strokes: SECOND_PLAYER_NINE[i] })),
    },
  },
];

export const cardPlayers: ScanPlayer[] = twoGolfersNine.map((scan, i) => ({
  player: i + 1,
  holes: scan.round.hole_scores.map((score) => ({ hole: score.hole_number, strokes: score.strokes })),
}));

export const UNSURE_HOLES = [4, 11];

const level = (value: number): FieldConfidenceDto["level"] => (value >= 0.85 ? "high" : value >= 0.65 ? "medium" : "very_low");
const confidence = (value: number): FieldConfidenceDto => ({
  final_confidence: value,
  level: level(value),
  validation_flags: [],
});

const strokesConfidence = (hole: number) => (hole === 4 ? 0.2 : hole === 11 ? 0.7 : 0.9);
const puttsConfidence = (hole: number) => (hole === 2 ? 0.25 : 0.85);

export const unsureCard: ScanDto = {
  ...scannedCard,
  round: {
    ...scannedCard.round,
    hole_scores: scannedCard.round.hole_scores.map((score, i) => ({
      ...score,
      strokes: score.hole_number === 4 ? null : score.strokes,
      putts: score.hole_number === 2 ? null : score.putts,
      shots_to_green: score.hole_number === 11 ? 5 : STROKES[i] - PUTTS[i],
    })),
  },
  confidence: {
    overall: 0.88,
    level: "high",
    hole_scores: PARS.map((_, i) => {
      const hole = i + 1;
      const overall = Math.min(strokesConfidence(hole), puttsConfidence(hole));
      return {
        hole_number: hole,
        fields: {
          strokes: confidence(strokesConfidence(hole)),
          putts: confidence(puttsConfidence(hole)),
          green_in_regulation: null,
        },
        overall,
        level: level(overall),
      };
    }),
  },
  fields_needing_review: [
    "Hole 2 putts out of range",
    "Hole 4 strokes missing",
    "Hole 11 score breakdown conflicts with total strokes",
  ],
  review_notes: [
    { hole_number: 2, field: "putts", message: REVIEW_REASONS.puttsOutOfRange },
    { hole_number: 4, field: "strokes", message: REVIEW_REASONS.strokesMissing },
    { hole_number: 11, field: "strokes", message: REVIEW_REASONS.breakdownConflict },
  ],
};

export const unsureNineCard: ScanDto = {
  ...nineCard,
  round: { ...nineCard.round, hole_scores: unsureCard.round.hole_scores.slice(0, 9) },
  confidence: { ...unsureCard.confidence, hole_scores: unsureCard.confidence.hole_scores.slice(0, 9) },
  review_notes: [
    { hole_number: null, field: null, message: REVIEW_REASONS.nameNotRead },
    { hole_number: 2, field: "putts", message: REVIEW_REASONS.puttsOutOfRange },
    { hole_number: 4, field: "strokes", message: REVIEW_REASONS.strokesMissing },
  ],
};

export const shotsCard: ScanDto = {
  ...scannedCard,
  round: {
    ...scannedCard.round,
    hole_scores: scannedCard.round.hole_scores.map((score, i) => ({ ...score, shots_to_green: STROKES[i] - PUTTS[i] })),
  },
};

export const GAP_HOLE = 7;

export const SCORE_ONLY_HOLE = 14;

export const gappedCard: ScanDto = {
  ...shotsCard,
  round: {
    ...shotsCard.round,
    hole_scores: shotsCard.round.hole_scores.map((score) =>
      score.hole_number === GAP_HOLE
        ? { ...score, strokes: null, putts: null, shots_to_green: null }
        : score.hole_number === SCORE_ONLY_HOLE
          ? { ...score, putts: null, shots_to_green: null }
          : score,
    ),
  },
  confidence: {
    overall: 0.9,
    level: "high",
    hole_scores: [
      {
        hole_number: GAP_HOLE,
        fields: { strokes: confidence(0.2), putts: null, green_in_regulation: null },
        overall: 0.2,
        level: "very_low",
      },
    ],
  },
  fields_needing_review: [`Hole ${GAP_HOLE} strokes missing`],
  review_notes: [{ hole_number: GAP_HOLE, field: "strokes", message: REVIEW_REASONS.strokesMissing }],
};

export const WORKED_OUT_HOLES = [3, 5, 7];

const WORKED_OUT: Record<number, ScannedHoleScoreDto> = {
  3: { ...scannedCard.round.hole_scores[2], shots_to_green: 1, calculated: ["putts"] },
  5: { ...scannedCard.round.hole_scores[4], shots_to_green: 1, calculated: ["shots_to_green"] },
  7: { ...scannedCard.round.hole_scores[6], shots_to_green: 4, calculated: ["strokes"] },
};

export const workedOutCard: ScanDto = {
  ...scannedCard,
  round: {
    ...scannedCard.round,
    hole_scores: scannedCard.round.hole_scores.map((score) => WORKED_OUT[score.hole_number] ?? score),
  },
  confidence: {
    overall: 0.9,
    level: "high",
    hole_scores: WORKED_OUT_HOLES.map((hole) => ({
      hole_number: hole,
      fields: { strokes: confidence(0.7), putts: confidence(hole === 3 ? 0.7 : 0.85), green_in_regulation: null },
      overall: 0.7,
      level: "medium",
    })),
  },
  fields_needing_review: WORKED_OUT_HOLES.map((hole) => `Hole ${hole} has a value worked out from the others`),
  review_notes: WORKED_OUT_HOLES.map((hole) => ({
    hole_number: hole,
    field: "strokes",
    message: REVIEW_REASONS.workedOut,
  })),
};

const TEE_CARD_PAR = [4, 4, 3, 5, 4, 4, 3, 5, 4, 4, 5, 3, 4, 4, 4, 3, 5, 4];
const TEE_CARD_STROKES = [5, 4, 3, 7, 4, 3, 2, 8, 4, 5, 3, 3, 4, 5, 4, 4, 5, 8];
const SHOTS_TO_GREEN = [3, 2, 1, 4, 2, 2, 1, 3, 2, 3, 2, 1, 2, 3, 2, 2, 3, 3];
const BLUE_YARDS = [402, 388, 176, 521, 410, 395, 162, 540, 418, 405, 512, 188, 377, 430, 392, 171, 548, 421];

export const scannedTeeCard: ScannedRoundDto = {
  course: {
    name: "Torrey Pines",
    location: "La Jolla, CA",
    par: 72,
    total_holes: 18,
    holes: TEE_CARD_PAR.map((par, i) => ({ number: i + 1, par, handicap: null })),
    tees: [
      {
        color: "Blue",
        slope_rating: 133,
        course_rating: 73.4,
        hole_yardages: Object.fromEntries(BLUE_YARDS.map((yards, i) => [String(i + 1), yards])),
        course_handicap: 13,
      },
    ],
  },
  tee_box: "Blue",
  date: null,
  hole_scores: TEE_CARD_STROKES.map((strokes, i) => ({
    hole_number: i + 1,
    strokes,
    putts: null,
    shots_to_green: SHOTS_TO_GREEN[i],
    fairway_hit: null,
    green_in_regulation: null,
    calculated: [],
  })),
  notes: null,
};
