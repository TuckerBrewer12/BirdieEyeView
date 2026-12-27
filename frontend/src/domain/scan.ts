import type { ScanDto, ScannedHoleScoreDto, ScanReviewNoteDto } from "@/types/api";
import { BACK_HOLES, FRONT_HOLES } from "./course";
import type { HoleEdits, PlayedNine, RoundFormat } from "./round";

export const SCAN_STEPS = ["Finding the course…", "Reading tees…", "Reading scores…", "Double-checking…"] as const;

export const SCAN_STEP_HOLD_MS = 3500;

export const SCAN_SLOW_AFTER_MS = 20_000;

export function scanStepAt(phase: number): { label: string; phase: number } {
  const shown = Math.min(Math.max(phase, 0), SCAN_STEPS.length - 1);
  return { label: SCAN_STEPS[shown], phase: shown };
}

export type ScoresWrittenAs = "strokes" | "toPar";

export type CardRow = "score" | "putts" | "shots";

export interface CardFacts {
  name: string;
  holes: RoundFormat;
  writtenAs: ScoresWrittenAs;
  putts: boolean;
  shotsToGreen: boolean;
  rowOrder?: readonly CardRow[];
  nameRow?: CardRow;
}

export interface PlayerHole {
  hole: number;
  strokes: number | null;
}

export interface ScanPlayer {
  player: number;
  holes: readonly PlayerHole[];
}

export const CHOOSE_PLAYER_TITLE = "Which player are you?";

export const CHOOSE_PLAYER_NOTE = "This card has more than one player. Pick yours, counting from the top of the card.";

export class PlayerChoiceNeeded extends Error {
  readonly players: readonly ScanPlayer[];

  constructor(players: readonly ScanPlayer[]) {
    super(CHOOSE_PLAYER_TITLE);
    this.name = "PlayerChoiceNeeded";
    this.players = players;
  }
}

export interface PlayerChoice {
  players: readonly ScanPlayer[];
  selected: number;
}

export function playerChoiceOf(players: readonly ScanPlayer[]): PlayerChoice {
  return { players, selected: Math.min(...players.map((option) => option.player)) };
}

export function playerLabel(player: number): string {
  return `Player ${player}`;
}

export function confirmPlayerLabel(player: number): string {
  return `Use ${playerLabel(player)}`;
}

export const NO_CARD_FACTS: CardFacts = { name: "", holes: 18, writtenAs: "strokes", putts: false, shotsToGreen: false };

export function playedNineOf(holes: RoundFormat, scannedHoles: readonly number[] = []): PlayedNine | null {
  if (holes !== 9) return null;
  return scannedHoles.length > 0 && scannedHoles.every((hole) => hole >= 10) ? "back" : "front";
}

const ROW_WORDS: Record<CardRow, string> = { score: "score", putts: "putts", shots: "shots to green" };

const ALL_ROWS: readonly CardRow[] = ["score", "putts", "shots"];

export function cardRows(facts: CardFacts): CardRow[] {
  const has = (row: CardRow) => row === "score" || (row === "putts" ? facts.putts : facts.shotsToGreen);
  const ordered = (facts.rowOrder ?? ALL_ROWS).filter(has);
  const added = ALL_ROWS.filter((row) => has(row) && !ordered.includes(row));
  return [...ordered, ...added];
}

export function nameRowOf(facts: CardFacts): CardRow {
  return facts.nameRow && cardRows(facts).includes(facts.nameRow) ? facts.nameRow : "score";
}

export function cardContext(facts: CardFacts, player: number | null = null): string {
  const parts: string[] = [];
  const name = facts.name.trim();
  if (name) parts.push(`my name is ${name}`);
  if (!facts.putts) parts.push("no putts recorded");
  if (facts.writtenAs === "toPar") parts.push("scores written to par");
  if (facts.holes === 9) parts.push("9 holes played");
  const rows = cardRows(facts);
  if (rows.length > 1) {
    parts.push(
      `name on ${ROW_WORDS[nameRowOf(facts)]} row`,
      `row order: ${rows.map((row) => ROW_WORDS[row]).join(", ")}`,
    );
  }
  if (player != null) parts.push(`I am player ${player}`);
  return parts.join(". ");
}

const SURE = "high";

const MAX_SHOTS_OR_PUTTS = 10;
const MAX_STROKES = 15;

export interface HoleFigures {
  strokes: number | null;
  putts: number | null;
  shots_to_green: number | null;
}

type Figure = keyof HoleFigures;

const EDIT_OF: Record<Figure, "strokes" | "putts" | "shots"> = { strokes: "strokes", putts: "putts", shots_to_green: "shots" };

const ROW_OF: Record<Figure, CardRow> = { strokes: "score", putts: "putts", shots_to_green: "shots" };

export const ONLY_SCORE: readonly CardRow[] = ["score"];

const workedOutOf = (hole: ScannedHoleScoreDto | undefined): readonly string[] => hole?.calculated ?? [];

function scoreFrom(shots: number | null, putts: number | null): number | null {
  if (shots == null || putts == null) return null;
  const strokes = shots + putts;
  return strokes >= 1 && strokes <= MAX_STROKES ? strokes : null;
}

function whatsLeft(strokes: number | null, taken: number | null, least: number): number | null {
  if (strokes == null || taken == null) return null;
  const left = strokes - taken;
  return left >= least && left <= MAX_SHOTS_OR_PUTTS ? left : null;
}

type HoleEdit = HoleEdits[number];

const isEdited = (edit: HoleEdit) => edit.strokes !== undefined || edit.putts !== undefined || edit.shots !== undefined;

function figuresRead(read: ScannedHoleScoreDto): HoleFigures {
  return { strokes: read.strokes, putts: read.putts, shots_to_green: read.shots_to_green };
}

function figuresGiven(read: ScannedHoleScoreDto, edit: HoleEdit): HoleFigures {
  const workedOut = workedOutOf(read);
  const given = (figure: Figure) => {
    const typed = edit[EDIT_OF[figure]];
    return typed !== undefined ? typed : workedOut.includes(figure) ? null : read[figure];
  };
  return { strokes: given("strokes"), putts: given("putts"), shots_to_green: given("shots_to_green") };
}

function figuresToRedo(read: ScannedHoleScoreDto, edit: HoleEdit, recorded: readonly CardRow[]): Record<Figure, boolean> {
  const workedOut = workedOutOf(read);
  const open = (figure: Figure) => edit[EDIT_OF[figure]] === undefined;
  const fromRecorded = (figure: Figure) => read[figure] == null && recorded.includes(ROW_OF[figure]);
  const scoreFromTyped = read.strokes == null && (edit.shots != null || edit.putts != null);
  return {
    strokes: open("strokes") && (workedOut.includes("strokes") || scoreFromTyped),
    putts: open("putts") && (workedOut.includes("putts") || fromRecorded("putts")),
    shots_to_green: open("shots_to_green") && (workedOut.includes("shots_to_green") || fromRecorded("shots_to_green")),
  };
}

export function holeFiguresAfter(
  read: ScannedHoleScoreDto,
  edit: HoleEdit = {},
  recorded: readonly CardRow[] = ONLY_SCORE,
): HoleFigures {
  if (!isEdited(edit)) return figuresRead(read);
  const given = figuresGiven(read, edit);
  const redo = figuresToRedo(read, edit, recorded);
  const strokes = redo.strokes ? scoreFrom(given.shots_to_green, given.putts) : given.strokes;
  const putts = redo.putts ? whatsLeft(strokes, given.shots_to_green, 0) : given.putts;
  const shots = redo.shots_to_green ? whatsLeft(strokes, putts, 1) : given.shots_to_green;
  return { strokes, putts, shots_to_green: shots };
}

const readOn = (scan: ScanDto, hole: number) => scan.round.hole_scores.find((score) => score.hole_number === hole);

const scoreNeverRead = (scan: ScanDto, hole: number) => readOn(scan, hole)?.strokes == null;

function scoreSettled(scan: ScanDto, edits: HoleEdits, hole: number): boolean {
  const { strokes, putts, shots } = edits[hole] ?? {};
  if (strokes !== undefined) return strokes !== null;
  const read = readOn(scan, hole);
  if (read?.strokes == null) return read != null && holeFiguresAfter(read, edits[hole]).strokes !== null;
  if (putts != null && shots != null) return workedOutOf(read).includes("strokes") || read.strokes === shots + putts;
  if (putts == null || read.shots_to_green == null) return false;
  if (workedOutOf(read).some((field) => field === "strokes" || field === "shots_to_green")) return false;
  return read.shots_to_green + putts === read.strokes;
}

export function strokesToCheck(scan: ScanDto, edits: HoleEdits = {}): number[] {
  return scan.confidence.hole_scores
    .filter((hole) => {
      const level = hole.fields.strokes?.level;
      return level != null && level !== SURE && !scoreSettled(scan, edits, hole.hole_number);
    })
    .map((hole) => hole.hole_number)
    .sort((a, b) => a - b);
}

export interface ReviewNote {
  hole: number | null;
  message: string;
}

const inHoleOrder = (a: ReviewNote, b: ReviewNote) => (a.hole ?? 0) - (b.hole ?? 0);

const notesOf = (scan: ScanDto): readonly ScanReviewNoteDto[] => scan.review_notes ?? [];

function noteSettled(scan: ScanDto, edits: HoleEdits, { hole_number: hole, field }: ScanReviewNoteDto): boolean {
  if (hole == null) return false;
  const { strokes, putts, shots, gir } = edits[hole] ?? {};
  if (field === "putts") return putts != null;
  if (field === "shots_to_green") return strokes != null || putts != null || shots != null || gir != null;
  return scoreSettled(scan, edits, hole);
}

export function notesToCheck(scan: ScanDto, edits: HoleEdits = {}): ReviewNote[] {
  return notesOf(scan)
    .filter((note) => !noteSettled(scan, edits, note))
    .map(({ hole_number, message }) => ({ hole: hole_number, message }))
    .sort(inHoleOrder);
}

const GAP = {
  score: "add the score.",
  putts: "add the putts.",
  shots: "add the shots to green.",
  shotsAndPutts: "add the shots to green and putts.",
};

function gapOn({ strokes, putts, shots_to_green }: HoleFigures, recorded: readonly CardRow[]): string | null {
  const recordsPutts = recorded.includes("putts");
  const recordsShots = recorded.includes("shots");
  const shots = recordsShots ? shots_to_green : null;
  if (strokes != null) return putts == null && shots == null && recordsPutts && recordsShots ? GAP.shotsAndPutts : null;
  if (putts == null && shots == null) return null;
  if (shots == null) return recordsShots ? GAP.shots : GAP.score;
  return putts == null && recordsPutts ? GAP.putts : GAP.score;
}

export function holesToFill(scan: ScanDto, edits: HoleEdits, recorded: readonly CardRow[]): ReviewNote[] {
  return scan.round.hole_scores
    .flatMap((read) => {
      const message = gapOn(holeFiguresAfter(read, edits[read.hole_number], recorded), recorded);
      return message === null ? [] : [{ hole: read.hole_number, message }];
    })
    .sort(inHoleOrder);
}

export function notesWithGaps(scan: ScanDto, edits: HoleEdits, gaps: readonly ReviewNote[]): ReviewNote[] {
  const notes = notesToCheck(scan, edits);
  const noted = new Set(notes.map(({ hole }) => hole));
  const neverFound = new Set(strokesToCheck(scan, edits).filter((hole) => noted.has(hole) && scoreNeverRead(scan, hole)));
  const said = gaps.filter(({ hole, message }) => message !== GAP.score || hole == null || !neverFound.has(hole));
  const half = new Set(said.map(({ hole }) => hole));
  return [...notes.filter(({ hole }) => !half.has(hole)), ...said].sort(inHoleOrder);
}

const FIGURE_OF_ROW: Record<CardRow, Figure> = { score: "strokes", putts: "putts", shots: "shots_to_green" };

export function rowsRecordedIn(scan: ScanDto): CardRow[] {
  const hasValue = (row: CardRow) => scan.round.hole_scores.some((hole) => hole?.[FIGURE_OF_ROW[row]] != null);
  return ALL_ROWS.filter((row) => row === "score" || hasValue(row));
}

const isCardRow = (value: unknown): value is CardRow => ALL_ROWS.some((row) => row === value);

export function recordedRowsFrom(stored: unknown, scan: ScanDto): CardRow[] {
  if (!Array.isArray(stored) || !stored.every(isCardRow)) return rowsRecordedIn(scan);
  return ALL_ROWS.filter((row) => stored.includes(row));
}

const NINE_HOLES: Record<PlayedNine, readonly number[]> = { front: FRONT_HOLES, back: BACK_HOLES };

const nineOfHole = (hole: number): PlayedNine => (hole >= 10 ? "back" : "front");

export function scansOneNine(scan: ScanDto): boolean {
  return new Set(scan.round.hole_scores.map((score) => nineOfHole(score.hole_number))).size === 1;
}

export function shiftedHoles<T>(byHole: Record<string, T>, shift: number): Record<number, T> {
  return Object.fromEntries(Object.entries(byHole).map(([hole, value]) => [Number(hole) + shift, value]));
}

export function renumberedScan(scan: ScanDto, shift: number): ScanDto {
  const { round, confidence } = scan;
  const course = round.course;
  return {
    ...scan,
    round: {
      ...round,
      hole_scores: round.hole_scores.map((score) => ({ ...score, hole_number: score.hole_number + shift })),
      course: course && {
        ...course,
        holes: course.holes.map((hole) => ({ ...hole, number: hole.number + shift })),
        tees: course.tees.map((tee) => ({ ...tee, hole_yardages: shiftedHoles(tee.hole_yardages, shift) })),
      },
    },
    confidence: {
      ...confidence,
      hole_scores: confidence.hole_scores.map((hole) => ({ ...hole, hole_number: hole.hole_number + shift })),
    },
    review_notes: notesOf(scan).map((note) => ({
      ...note,
      hole_number: note.hole_number == null ? null : note.hole_number + shift,
    })),
  };
}

function onlyHoles(scan: ScanDto, holes: readonly number[]): ScanDto {
  const { round, confidence } = scan;
  const course = round.course;
  const kept = (hole: number) => holes.includes(hole);
  const cut = round.hole_scores.some((score) => !kept(score.hole_number));
  return {
    ...scan,
    round: {
      ...round,
      hole_scores: round.hole_scores.filter((score) => kept(score.hole_number)),
      course: course && {
        ...course,
        holes: course.holes.filter((hole) => kept(hole.number)),
        tees: course.tees.map((tee) => ({
          ...tee,
          course_handicap: cut ? null : tee.course_handicap,
          hole_yardages: Object.fromEntries(Object.entries(tee.hole_yardages).filter(([hole]) => kept(Number(hole)))),
        })),
      },
    },
    confidence: { ...confidence, hole_scores: confidence.hole_scores.filter((hole) => kept(hole.hole_number)) },
    review_notes: notesOf(scan).filter((note) => note.hole_number == null || kept(note.hole_number)),
  };
}

export type CourseHoleCount = 9 | 18;

export function courseHoleCount(count: number | null | undefined): CourseHoleCount | null {
  return count === 9 || count === 18 ? count : null;
}

export function scanHoleCount(scan: ScanDto, picked?: number | null): CourseHoleCount | null {
  return courseHoleCount(picked) ?? courseHoleCount(scan.round.course?.total_holes);
}

function withoutCardLayout(scan: ScanDto): ScanDto {
  const course = scan.round.course;
  return {
    ...scan,
    round: {
      ...scan.round,
      course: course && {
        ...course,
        par: null,
        holes: [],
        tees: course.tees.map((tee) => ({ ...tee, hole_yardages: {} })),
      },
    },
  };
}

export function scanOnNine(scan: ScanDto, nine: PlayedNine | null, holeCount: CourseHoleCount | null): ScanDto {
  if (!nine) return scan;
  const holes = NINE_HOLES[nine];
  const onNine = scan.round.hole_scores.some((score) => holes.includes(score.hole_number));
  if (onNine) return onlyHoles(scan, holes);
  const moved = renumberedScan(scan, nine === "back" ? 9 : -9);
  return onlyHoles(holeCount === 18 ? withoutCardLayout(moved) : moved, holes);
}
