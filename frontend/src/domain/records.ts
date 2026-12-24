import { BACK_HOLES, FRONT_HOLES } from "./course";
import type { RoundSummary } from "./round";

export const ROUNDS_BEFORE_RECORDS = 10;

export type RecordMarkKind =
  | "lowest-score"
  | "highest-score"
  | "fewest-putts"
  | "most-putts"
  | "most-gir"
  | "fewest-gir"
  | "most-played";

export interface RecordMark {
  kind: RecordMarkKind;
  value: number;
}

interface RoundRule {
  kind: RecordMarkKind;
  figure: (round: RoundSummary) => number | null;
  beats: (value: number, held: number) => boolean;
}

const fewer = (value: number, held: number) => value < held;
const more = (value: number, held: number) => value > held;

const ROUND_RULES: readonly RoundRule[] = [
  { kind: "lowest-score", figure: (round) => round.score, beats: fewer },
  { kind: "highest-score", figure: (round) => round.score, beats: more },
  { kind: "fewest-putts", figure: (round) => round.putts, beats: fewer },
  { kind: "most-putts", figure: (round) => round.putts, beats: more },
  { kind: "most-gir", figure: (round) => round.gir, beats: more },
  { kind: "fewest-gir", figure: (round) => round.gir, beats: fewer },
];

const FULL_ROUND_HOLES = FRONT_HOLES.length + BACK_HOLES.length;

interface Holder {
  id: string;
  date: string;
  value: number;
}

function isFullRound(round: RoundSummary): boolean {
  return round.holes.length === FULL_ROUND_HOLES && round.holes.every((hole) => hole.strokes != null);
}

function enoughRounds(rounds: readonly RoundSummary[]): boolean {
  return rounds.length >= ROUNDS_BEFORE_RECORDS;
}

function takesOver(candidate: Holder, held: Holder | null, beats: (value: number, held: number) => boolean): boolean {
  if (!held) return true;
  if (beats(candidate.value, held.value)) return true;
  return candidate.value === held.value && candidate.date > held.date;
}

function holderOf(candidates: readonly Holder[], beats: (value: number, held: number) => boolean): Holder | null {
  let held: Holder | null = null;
  for (const candidate of candidates) {
    if (takesOver(candidate, held, beats)) held = candidate;
  }
  return held;
}

function spread(candidates: readonly Holder[]): boolean {
  return candidates.some((candidate) => candidate.value !== candidates[0]?.value);
}

function figures(rounds: readonly RoundSummary[], figure: (round: RoundSummary) => number | null): Holder[] {
  return rounds.flatMap((round) => {
    const value = figure(round);
    return value == null ? [] : [{ id: round.id, date: round.date ?? "", value }];
  });
}

export function roundRecords(rounds: readonly RoundSummary[]): Map<string, RecordMark[]> {
  const records = new Map<string, RecordMark[]>();
  if (!enoughRounds(rounds)) return records;
  const counted = rounds.filter(isFullRound);
  for (const rule of ROUND_RULES) {
    const candidates = figures(counted, rule.figure);
    const held = spread(candidates) ? holderOf(candidates, rule.beats) : null;
    if (!held) continue;
    records.set(held.id, [...(records.get(held.id) ?? []), { kind: rule.kind, value: held.value }]);
  }
  return records;
}

export function mostPlayedCourse(rounds: readonly RoundSummary[]): { courseId: string; mark: RecordMark } | null {
  if (!enoughRounds(rounds)) return null;
  const courses = new Map<string, Holder>();
  for (const round of rounds.filter(isFullRound)) {
    const id = round.course?.id;
    if (!id) continue;
    const date = round.date ?? "";
    const seen = courses.get(id);
    courses.set(id, { id, value: (seen?.value ?? 0) + 1, date: seen && seen.date > date ? seen.date : date });
  }
  const held = holderOf([...courses.values()], more);
  return held && { courseId: held.id, mark: { kind: "most-played", value: held.value } };
}
