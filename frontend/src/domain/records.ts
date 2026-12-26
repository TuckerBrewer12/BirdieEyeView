import type { RoundSummary } from "./round";

export type RecordMarkKind = "lowest-score" | "highest-score" | "fewest-putts" | "most-putts" | "most-played";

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
];

interface Holder {
  id: string;
  value: number;
}

function holderOf(rounds: readonly RoundSummary[], rule: RoundRule): Holder | null {
  let held: Holder | null = null;
  for (const round of rounds) {
    const value = rule.figure(round);
    if (value == null) continue;
    if (!held || rule.beats(value, held.value)) held = { id: round.id, value };
  }
  return held;
}

export function roundRecords(rounds: readonly RoundSummary[]): Map<string, RecordMark[]> {
  const records = new Map<string, RecordMark[]>();
  const fullRounds = rounds.filter((round) => round.format !== 9);
  for (const rule of ROUND_RULES) {
    const held = holderOf(fullRounds, rule);
    if (!held) continue;
    records.set(held.id, [...(records.get(held.id) ?? []), { kind: rule.kind, value: held.value }]);
  }
  return records;
}

export function mostPlayedCourse(rounds: readonly RoundSummary[]): { courseId: string; mark: RecordMark } | null {
  const counts = new Map<string, number>();
  for (const round of rounds) {
    const id = round.course?.id;
    if (id) counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  let held: { courseId: string; mark: RecordMark } | null = null;
  for (const [courseId, count] of counts) {
    if (!held || count > held.mark.value) held = { courseId, mark: { kind: "most-played", value: count } };
  }
  return held;
}
