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

const workedOutOf = (hole: ScannedHoleScoreDto | undefined): readonly string[] => hole?.calculated ?? [];

function scoreFrom(shots: number | null, putts: number | null): number | null {
  return shots == null || putts == null || shots + putts > MAX_STROKES ? null : shots + putts;
}

function whatsLeft(strokes: number | null, taken: number | null, least: number): number | null {
  if (strokes == null || taken == null) return null;
  const left = strokes - taken;
  return left >= least && left <= MAX_SHOTS_OR_PUTTS ? left : null;
}

export function holeFiguresAfter(read: ScannedHoleScoreDto, edit: HoleEdits[number] = {}): HoleFigures {
  const workedOut = workedOutOf(read);
  const strokesTyped = edit.strokes !== undefined;
  const puttsTyped = edit.putts !== undefined;
  const putts = puttsTyped ? (edit.putts ?? null) : read.putts;
  if (!strokesTyped && !puttsTyped) return { strokes: read.strokes, putts, shots_to_green: read.shots_to_green };

  const shotsRead = read.shots_to_green;
  const strokesWorkedOut = workedOut.includes("strokes") ? scoreFrom(shotsRead, putts) : read.strokes;
  const strokes = strokesTyped ? (edit.strokes ?? null) : strokesWorkedOut;
  return {
    strokes,
    putts: workedOut.includes("putts") && !puttsTyped ? whatsLeft(strokes, shotsRead, 0) : putts,
    shots_to_green: workedOut.includes("shots_to_green") ? whatsLeft(strokes, putts, 1) : shotsRead,
  };
}

function scoreSettled(scan: ScanDto, edits: HoleEdits, hole: number): boolean {
  const { strokes, putts } = edits[hole] ?? {};
  if (strokes !== undefined) return strokes !== null;
  const read = scan.round.hole_scores.find((score) => score.hole_number === hole);
  if (putts == null || read?.strokes == null || read.shots_to_green == null) return false;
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

const notesOf = (scan: ScanDto): readonly ScanReviewNoteDto[] => scan.review_notes ?? [];

function noteSettled(scan: ScanDto, edits: HoleEdits, { hole_number: hole, field }: ScanReviewNoteDto): boolean {
  if (hole == null) return false;
  const { strokes, putts, gir } = edits[hole] ?? {};
  if (field === "putts") return putts != null;
  if (field === "shots_to_green") return strokes != null || putts != null || gir != null;
  return scoreSettled(scan, edits, hole);
}

export function notesToCheck(scan: ScanDto, edits: HoleEdits = {}): ReviewNote[] {
  return notesOf(scan)
    .filter((note) => !noteSettled(scan, edits, note))
    .map(({ hole_number, message }) => ({ hole: hole_number, message }))
    .sort((a, b) => (a.hole ?? 0) - (b.hole ?? 0));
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

export function scanOnNine(scan: ScanDto, nine: PlayedNine | null): ScanDto {
  if (!nine) return scan;
  const holes = NINE_HOLES[nine];
  const onNine = scan.round.hole_scores.some((score) => holes.includes(score.hole_number));
  return onlyHoles(onNine ? scan : renumberedScan(scan, nine === "back" ? 9 : -9), holes);
}
