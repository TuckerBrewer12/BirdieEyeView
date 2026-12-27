import type { FailureReason } from "../../domain/scanReport";
import type { ScanDto, ScanPlayerChoiceDto } from "../../types/api";

export const SEVERAL_PLAYERS = "This card has more than one player. Choose which one is you.";

export const TWO_PHOTOS_ARE_EIGHTEEN = "Two photos make 18 holes. Remove one to scan 9 holes.";

export function cardTextOf(fileName: string): string {
  return `| HOLE | ${fileName} |`;
}

export function playerChoiceFor(scans: readonly ScanDto[]): ScanPlayerChoiceDto {
  return {
    detail: SEVERAL_PLAYERS,
    code: "choose_player",
    players: scans.map((scan, i) => ({
      player: i + 1,
      hole_scores: scan.round.hole_scores.map((score) => ({ hole_number: score.hole_number, strokes: score.strokes })),
    })),
  };
}

export const REVIEW_REASONS = {
  strokesMissing: "no score was found. Add it.",
  puttsOutOfRange: "the putts couldn't be read. Add them.",
  shotsOutOfRange: "the shots to green couldn't be read. Check the green in regulation.",
  breakdownConflict: "shots to green and putts don't add up to the score. Check the score and putts.",
  workedOut:
    "a value here was worked out from the others, not read from the card. Check the score, shots to green and putts.",
  nameNotRead: "Your name couldn't be read, so these scores come from the only row without a name. Check they're yours.",
};

export interface UnreadCard {
  reason: FailureReason;
  holes: readonly number[];
  photos?: readonly (1 | 2)[];
}

export const UNREAD_HOLE: UnreadCard = { reason: "HOLE_NOT_READ", holes: [7] };

export const SECOND_PHOTO_UNREAD: UnreadCard = { reason: "HOLE_NUMBERS_NOT_FOUND", holes: [], photos: [2] };

export const NEITHER_PHOTO_READ: UnreadCard = { reason: "HOLE_NUMBERS_NOT_FOUND", holes: [], photos: [1, 2] };

export const TWO_FRONTS: UnreadCard = { reason: "TWO_FRONT_NINES", holes: [], photos: [1, 2] };

export const PHOTOS_THAT_DONT_PAIR: readonly UnreadCard[] = [
  TWO_FRONTS,
  { reason: "TWO_BACK_NINES", holes: [], photos: [1, 2] },
  { reason: "TOO_MANY_HOLES", holes: [], photos: [1, 2] },
  { reason: "UNEVEN_NINES", holes: [], photos: [1, 2] },
  { reason: "GOLFERS_DONT_MATCH", holes: [], photos: [1, 2] },
];

export const SCAN_LIMIT_REACHED = "Scorecard scan limit reached. Please try again later.";

export const UNREAD_CARDS: readonly UnreadCard[] = [
  { reason: "PLAYER_NAME_NOT_FOUND", holes: [] },
  { reason: "DIFFERENT_NAME_ON_SCORES", holes: [] },
  { reason: "UNEVEN_NINES", holes: [] },
  { reason: "HOLE_NUMBERS_NOT_FOUND", holes: [] },
  { reason: "TOO_MANY_HOLES", holes: [] },
  { reason: "TWO_FRONT_NINES", holes: [] },
  { reason: "TWO_BACK_NINES", holes: [] },
  { reason: "GOLFERS_DONT_MATCH", holes: [] },
  UNREAD_HOLE,
  { reason: "HOLES_NOT_READ", holes: [2, 7] },
  { reason: "UNREADABLE_SCORE_ROWS", holes: [] },
  { reason: "SEVERAL_PLAYERS_ENTER_NAME", holes: [] },
  { reason: "OCR_TEXT_TOO_LONG", holes: [] },
];

const FAILURE_MESSAGES: Record<FailureReason, string> = {
  PLAYER_NAME_NOT_FOUND:
    "Your name wasn't found on the card. Enter it exactly as it's written there, or try a clearer photo.",
  DIFFERENT_NAME_ON_SCORES:
    "The score row has a different name than yours. Check your name and the row order, then try again.",
  UNEVEN_NINES:
    "The front and back nine have a different number of score rows. Make sure every row is in the photo, then try again.",
  HOLE_NUMBERS_NOT_FOUND:
    "The hole numbers couldn't be found. Take the photo again with the whole row of hole numbers in it.",
  TOO_MANY_HOLES: "These photos show more than 18 holes. If one photo has the whole card, remove the other.",
  TWO_FRONT_NINES: "Both photos show holes 1 to 9. Replace one with the other side of the card.",
  TWO_BACK_NINES: "Both photos show holes 10 to 18. Replace one with the other side of the card.",
  GOLFERS_DONT_MATCH:
    "These photos don't go together: the golfers' names or rows don't match. Use the two sides of the same card.",
  HOLE_NOT_READ: "Hole {hole} couldn't be read. Check it's filled in, then try a closer, brighter photo.",
  HOLES_NOT_READ: "Several holes couldn't be read. Check they're filled in, then try a closer, brighter photo.",
  UNREADABLE_SCORE_ROWS:
    "Your scores couldn't be read. Lay the card flat in good light, get all of it in the photo, and try again.",
  SEVERAL_PLAYERS_ENTER_NAME:
    "This card has more than one player. Enter your name as it is written on the card and scan again.",
  OCR_TEXT_TOO_LONG: "This file has more text than a scorecard. Try a photo of just the card.",
};

export function unreadCardMessage({ reason, holes }: UnreadCard): string {
  return FAILURE_MESSAGES[reason].replace("{hole}", String(holes[0]));
}

export function unreadCardReply(card: UnreadCard) {
  const stage = card.reason === "OCR_TEXT_TOO_LONG" ? "ocr" : "parse";
  return { detail: unreadCardMessage(card), failure: { category: "unreadable_scores", stage, ...card } } as const;
}

export function chosenPlayer(userContext: string | undefined): number | null {
  const chosen = /\bI am player (\d+)\b/i.exec(userContext ?? "");
  return chosen ? Number(chosen[1]) : null;
}
