import type { HoleScoreDto, RoundDto, RoundSummaryDto, ScoreCountsDto, UserTeeDto } from "../../types/api";
import { coursePar, courseResponse, type StoredCourse } from "./courseResponses";

export interface StoredHole {
  hole_number: number;
  strokes: number | null;
  putts: number | null;
  fairway_hit: boolean | null;
  green_in_regulation: boolean | null;
  par_played: number | null;
  handicap_played: number | null;
}

export interface StoredRound {
  id: string;
  course: StoredCourse | null;
  tee_box: string | null;
  date: string | null;
  hole_scores: StoredHole[];
  notes: string | null;
  course_name_played: string | null;
  user_tee: UserTeeDto | null;
  intended_holes?: number[] | null;
}

type ScoreKind = NonNullable<HoleScoreDto["kind"]>;

function sum(values: number[]): number {
  return values.reduce((total, value) => total + value, 0);
}

function holePar(round: StoredRound, hole: StoredHole): number | null {
  return round.course?.holes.find((h) => h.number === hole.hole_number)?.par ?? hole.par_played;
}

function holeHandicap(round: StoredRound, hole: StoredHole): number | null {
  return round.course?.holes.find((h) => h.number === hole.hole_number)?.handicap ?? hole.handicap_played;
}

function intendedHoles(round: StoredRound): number[] | null {
  if (round.intended_holes) return round.intended_holes;
  const layout = round.course?.holes.length ?? 0;
  if (layout === 9) return holeNumbers(1, 9);
  if (layout === 18 || new Set(round.hole_scores.map((h) => h.hole_number)).size === 18) return holeNumbers(1, 18);
  return null;
}

function playedNine(round: StoredRound): { first: number; last: number } | null {
  const intended = intendedHoles(round);
  if (intended?.length !== 9) return null;
  return { first: intended[0], last: intended[8] };
}

function teePlayed(round: StoredRound): {
  total_yardage?: number | null;
  hole_yardages: Record<string, number>;
  course_handicap?: number | null;
  front_nine_course_handicap?: number | null;
  back_nine_course_handicap?: number | null;
} | null {
  const color = round.tee_box?.toLowerCase();
  const tee = color ? round.course?.tees.find((t) => t.color?.toLowerCase() === color) : undefined;
  return tee ?? round.user_tee ?? null;
}

function holeYardage(round: StoredRound, holeNumber: number): number | null {
  return teePlayed(round)?.hole_yardages[holeNumber] ?? null;
}

function totalYardage(round: StoredRound): number | null {
  const tee = teePlayed(round);
  if (!tee) return null;
  const nine = playedNine(round);
  if (nine) return allOrNull(holeNumbers(nine.first, nine.last).map((n) => holeYardage(round, n)));
  if (tee.total_yardage != null) return tee.total_yardage;
  const yards = Object.values(tee.hole_yardages);
  return yards.length > 0 ? sum(yards) : null;
}

function kindFor(toPar: number | null): ScoreKind | null {
  if (toPar == null) return null;
  if (toPar <= -2) return "eagle";
  if (toPar >= 4) return "quad";
  return (["birdie", "par", "bogey", "double", "triple"] as const)[toPar + 1];
}

function roundPar(round: StoredRound): number | null {
  const nine = playedNine(round);
  if (nine) return nineFigures(round, nine.first, nine.last).par;
  if (round.course) return coursePar(round.course);
  const pars = round.hole_scores.map((h) => h.par_played).filter((p): p is number => p != null);
  return pars.length > 0 ? sum(pars) : null;
}

function holesPlayed(round: StoredRound): number {
  return round.hole_scores.filter((h) => h.strokes != null).length;
}

function toPar(round: StoredRound, total: number | null): number | null {
  if (total == null) return null;
  const pars = round.hole_scores.filter((h) => h.strokes != null).map((h) => holePar(round, h));
  const played = pars.length > 0 && pars.every((p) => p != null) ? sum(pars as number[]) : null;
  const par = played ?? (holesPlayed(round) >= 18 ? roundPar(round) : null);
  return par != null ? total - par : null;
}

function courseHandicap(round: StoredRound): number | null {
  const nine = playedNine(round);
  const tee = teePlayed(round);
  if (nine) {
    if (nineTotal(round.hole_scores, nine.first, nine.last) == null) return null;
    return (nine.first === 1 ? tee?.front_nine_course_handicap : tee?.back_nine_course_handicap) ?? null;
  }
  return holesPlayed(round) >= 18 ? (tee?.course_handicap ?? null) : null;
}

function nineTotal(holes: StoredHole[], first: number, last: number): number | null {
  const strokes = holes
    .filter((h) => h.hole_number >= first && h.hole_number <= last && h.strokes != null)
    .map((h) => h.strokes!);
  return strokes.length === 9 ? sum(strokes) : null;
}

function holeNumbers(first: number, last: number): number[] {
  return Array.from({ length: last - first + 1 }, (_, i) => first + i);
}

function allOrNull(values: (number | null)[]): number | null {
  return values.some((v) => v == null) ? null : sum(values as number[]);
}

function nineFigures(round: StoredRound, first: number, last: number) {
  const onNine = round.hole_scores.filter((h) => h.hole_number >= first && h.hole_number <= last);
  const scored = onNine.filter((h) => h.strokes != null);
  const par = allOrNull(
    holeNumbers(first, last).map((n) => {
      const hole = round.hole_scores.find((h) => h.hole_number === n);
      return hole ? holePar(round, hole) : round.course?.holes.find((h) => h.number === n)?.par ?? null;
    }),
  );
  const strokes = nineTotal(round.hole_scores, first, last);
  return {
    par,
    to_par: strokes != null && par != null ? strokes - par : null,
    putts: scored.length > 0 && scored.every((h) => h.putts != null) ? sum(scored.map((h) => h.putts!)) : null,
    gir: countTrue(onNine.map((h) => h.green_in_regulation)),
    yards: allOrNull(holeNumbers(first, last).map((n) => holeYardage(round, n))),
  };
}

function countTrue(values: (boolean | null)[]): number | null {
  const recorded = values.filter((v): v is boolean => v != null);
  return recorded.length > 0 ? recorded.filter(Boolean).length : null;
}

function holeToPar(round: StoredRound, hole: StoredHole): number | null {
  const par = holePar(round, hole);
  return hole.strokes != null && par != null ? hole.strokes - par : null;
}

function runningToPar(round: StoredRound): Map<number, number> {
  const running = new Map<number, number>();
  let total = 0;
  for (const hole of [...round.hole_scores].sort((a, b) => a.hole_number - b.hole_number)) {
    const toPar = holeToPar(round, hole);
    if (toPar == null) continue;
    total += toPar;
    running.set(hole.hole_number, total);
  }
  return running;
}

function worstStretch(round: StoredRound): RoundDto["worst_stretch"] {
  const toPar = new Map(round.hole_scores.map((hole) => [hole.hole_number, holeToPar(round, hole)]));
  let worst: RoundDto["worst_stretch"] = null;
  for (const first of [...toPar.keys()].sort((a, b) => a - b)) {
    const run = holeNumbers(first, first + 3).map((n) => toPar.get(n));
    if (run.some((v) => v == null)) continue;
    const over = sum(run as number[]);
    if (over >= 2 && (worst == null || over > worst.to_par)) worst = { first_hole: first, last_hole: first + 3, to_par: over };
  }
  return worst;
}

function holeResponses(round: StoredRound): HoleScoreDto[] {
  const running = runningToPar(round);
  return round.hole_scores.map((hole) => {
    const par = holePar(round, hole);
    const toPar = holeToPar(round, hole);
    return {
      ...hole,
      net_score: null,
      shots_to_green: null,
      played: hole.strokes != null ? true : null,
      par,
      handicap: holeHandicap(round, hole),
      yardage: holeYardage(round, hole.hole_number),
      to_par: toPar,
      kind: kindFor(toPar),
      three_putt: hole.putts != null && hole.putts >= 3,
      running_to_par: running.get(hole.hole_number) ?? null,
    };
  });
}

function figures(round: StoredRound, holes: HoleScoreDto[]) {
  const scored = round.hole_scores.filter((h) => h.strokes != null);
  const total = scored.length > 0 ? sum(scored.map((h) => h.strokes!)) : null;
  const scoreCounts: ScoreCountsDto = { eagle: 0, birdie: 0, par: 0, bogey: 0, double: 0, triple: 0, quad: 0 };
  for (const hole of holes) if (hole.kind) scoreCounts[hole.kind] += 1;
  return {
    total_score: total,
    par: roundPar(round),
    to_par: toPar(round, total),
    front_nine: nineTotal(round.hole_scores, 1, 9),
    back_nine: nineTotal(round.hole_scores, 10, 18),
    total_putts:
      scored.length > 0 && scored.every((h) => h.putts != null) ? sum(scored.map((h) => h.putts!)) : null,
    total_gir: countTrue(round.hole_scores.map((h) => h.green_in_regulation)),
    fairways_hit: countTrue(round.hole_scores.map((h) => h.fairway_hit)),
    nines: { front: nineFigures(round, 1, 9), back: nineFigures(round, 10, 18) },
    yards: totalYardage(round),
    score_counts: scoreCounts,
    holes_played: holesPlayed(round),
  };
}

export function roundResponse(round: StoredRound): RoundDto {
  const holes = holeResponses(round);
  const figured = figures(round, holes);
  const handicap = courseHandicap(round);
  return {
    ...round,
    ...figured,
    course: round.course ? courseResponse(round.course) : null,
    hole_scores: holes,
    intended_holes: intendedHoles(round),
    course_handicap: handicap,
    net_score: handicap != null && figured.total_score != null ? figured.total_score - handicap : null,
    worst_stretch: worstStretch(round),
  };
}

function roundFormat(round: StoredRound): 9 | 18 | null {
  const intended = intendedHoles(round);
  return intended ? (intended.length === 9 ? 9 : 18) : null;
}

export function listRanks(rounds: StoredRound[]): { best: number | null; worst: number | null }[] {
  const keyed = rounds.map((round, i) => {
    const scored = round.hole_scores.filter((h) => h.strokes != null);
    const total = scored.length > 0 ? sum(scored.map((h) => h.strokes!)) : null;
    const nine = roundFormat(round) === 9;
    return { i, nine, short: holesPlayed(round) < (nine ? 9 : 18), toPar: toPar(round, total) };
  });
  const placed = keyed.filter((k) => k.toPar != null);
  const groups = [placed.filter((k) => !k.nine), placed.filter((k) => k.nine)];
  const place = (direction: 1 | -1) => {
    const ranks: (number | null)[] = rounds.map(() => null);
    for (const group of groups) {
      [...group]
        .sort((a, b) => Number(a.short) - Number(b.short) || direction * (a.toPar! - b.toPar!) || a.i - b.i)
        .forEach((k, at) => (ranks[k.i] = at + 1));
    }
    return ranks;
  };
  const best = place(1);
  const worst = place(-1);
  return rounds.map((_, i) => ({ best: best[i] ?? null, worst: worst[i] ?? null }));
}

export function summaryResponse(
  round: StoredRound,
  ranks: { best: number | null; worst: number | null } = { best: null, worst: null },
): RoundSummaryDto {
  const holes = holeResponses(round);
  const { total_score, to_par, front_nine, back_nine, total_putts, score_counts } = figures(round, holes);
  return {
    id: round.id,
    course_id: round.course?.id ?? null,
    course_name: round.course_name_played ?? round.course?.name ?? null,
    tee_box: round.tee_box,
    date: round.date,
    holes: roundFormat(round),
    holes_played: holesPlayed(round),
    total_score,
    to_par,
    front_nine,
    back_nine,
    total_putts,
    score_counts,
    hole_scores: holes.map(({ hole_number, strokes, kind, running_to_par }) => ({ hole_number, strokes, kind, running_to_par })),
    best_rank: ranks.best,
    worst_rank: ranks.worst,
  };
}

function storedHoles(holes: HoleScoreDto[]): StoredHole[] {
  return holes.map((h) => ({
    hole_number: h.hole_number,
    strokes: h.strokes,
    putts: h.putts,
    fairway_hit: h.fairway_hit,
    green_in_regulation: h.green_in_regulation,
    par_played: h.par_played,
    handicap_played: h.handicap_played,
  }));
}

export function storedFromRound(round: RoundDto): StoredRound {
  return {
    id: round.id ?? "",
    course: round.course,
    tee_box: round.tee_box,
    date: round.date,
    hole_scores: storedHoles(round.hole_scores),
    notes: round.notes,
    course_name_played: round.course_name_played,
    user_tee: round.user_tee,
    intended_holes: round.intended_holes,
  };
}
