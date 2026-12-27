import { formatSigned, pluralNoun } from "./format";

export const SCORE_KINDS = [
  "eagle",
  "birdie",
  "par",
  "bogey",
  "double",
  "triple",
  "quad",
] as const;

export type ScoreKind = (typeof SCORE_KINDS)[number];

export type ScoreMix = Record<ScoreKind, number>;

export interface ScoreTypeShares {
  eagle: number;
  birdie: number;
  par: number;
  bogey: number;
  double_bogey: number;
  triple_bogey: number;
  quad_bogey: number;
}

export function scoreMixFrom(row: { [K in keyof ScoreTypeShares]: number | null }): ScoreMix {
  return {
    eagle: row.eagle ?? 0,
    birdie: row.birdie ?? 0,
    par: row.par ?? 0,
    bogey: row.bogey ?? 0,
    double: row.double_bogey ?? 0,
    triple: row.triple_bogey ?? 0,
    quad: row.quad_bogey ?? 0,
  };
}

export interface CareerScoreTotals {
  total_albatrosses: number;
  total_eagles: number;
  total_birdies: number;
  total_pars: number;
  total_bogeys: number;
  total_double_bogeys: number;
  total_triple_bogeys: number;
  total_quad_bogeys_plus: number;
}

export function scoreCountsFromTotals(totals: CareerScoreTotals): ScoreMix {
  return {
    eagle: totals.total_eagles + totals.total_albatrosses,
    birdie: totals.total_birdies,
    par: totals.total_pars,
    bogey: totals.total_bogeys,
    double: totals.total_double_bogeys,
    triple: totals.total_triple_bogeys,
    quad: totals.total_quad_bogeys_plus,
  };
}

export function scoreKind(
  strokes: number | null | undefined,
  par: number | null | undefined,
): ScoreKind | null {
  if (strokes == null || par == null) return null;
  const diff = strokes - par;
  if (diff <= -2) return "eagle";
  if (diff === -1) return "birdie";
  if (diff === 0) return "par";
  if (diff === 1) return "bogey";
  if (diff === 2) return "double";
  if (diff === 3) return "triple";
  return "quad";
}

export function strokesToPar(
  strokes: number | null | undefined,
  par: number | null | undefined,
): number | null {
  if (strokes == null || par == null) return null;
  return strokes - par;
}

const SCORE_KIND_LABEL: Record<ScoreKind, { one: string; many: string }> = {
  eagle: { one: "Eagle+", many: "Eagles+" },
  birdie: { one: "Birdie", many: "Birdies" },
  par: { one: "Par", many: "Pars" },
  bogey: { one: "Bogey", many: "Bogeys" },
  double: { one: "Double", many: "Doubles" },
  triple: { one: "Triple", many: "Triples" },
  quad: { one: "Quad+", many: "Quads+" },
};

export function girRuledOut(
  strokes: number | null | undefined,
  putts: number | null | undefined,
  par: number | null | undefined,
): boolean {
  if (strokes == null || putts == null || par == null) return false;
  return strokes - putts > par - 2;
}

export function scoreKindLabel(kind: ScoreKind): string {
  return SCORE_KIND_LABEL[kind].one;
}

export function scoreKindNoun(kind: ScoreKind, count: number): string {
  return count === 1 ? SCORE_KIND_LABEL[kind].one : SCORE_KIND_LABEL[kind].many;
}

export function scoreKindManyLabel(kind: ScoreKind): string {
  return SCORE_KIND_LABEL[kind].many;
}

export function scoreKindCountLabel(kind: ScoreKind, count: number): string {
  return pluralNoun(count, SCORE_KIND_LABEL[kind].one, SCORE_KIND_LABEL[kind].many);
}

export function toParLabel(toPar: number | null | undefined): string | null {
  if (toPar == null) return null;
  if (toPar === 0) return "E";
  if (toPar > 0) return `+${toPar}`;
  return `${toPar}`;
}

export function roundAverageToPar(value: number): number {
  return (Math.sign(value) * Math.round(Math.abs(value) * 100)) / 100;
}

export function formatAverageToPar(value: number): string {
  return toParLabel(roundAverageToPar(value)) ?? "E";
}

export function roundAverageToParTenths(value: number): number {
  return (Math.sign(value) * Math.round(Math.abs(value) * 10)) / 10;
}

export function formatAverageToParTenths(value: number | null | undefined): string {
  if (value == null) return "—";
  const tenths = roundAverageToParTenths(value);
  return tenths === 0 ? "E" : formatSigned(tenths, 1);
}

export function playedScoreKinds(
  counts: Partial<Record<ScoreKind, number | null>>,
): { kind: ScoreKind; count: number }[] {
  return SCORE_KINDS.flatMap((kind) => {
    const count = counts[kind] ?? 0;
    return count > 0 ? [{ kind, count }] : [];
  });
}

export const FOLDED_SCORE_KINDS: readonly ScoreKind[] = SCORE_KINDS.filter((kind) => kind !== "quad");

export function foldedCount(counts: Record<ScoreKind, number>, kind: ScoreKind): number {
  return kind === "triple" ? counts.triple + counts.quad : counts[kind];
}

export function foldedKindLabel(kind: ScoreKind, many = false): string {
  const word = many ? SCORE_KIND_LABEL[kind].many : SCORE_KIND_LABEL[kind].one;
  return kind === "triple" ? `${word}+` : word;
}
