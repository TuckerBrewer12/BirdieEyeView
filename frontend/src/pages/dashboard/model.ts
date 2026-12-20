import type { ScoreMix } from "@/domain/score";
import type { DashboardDto, GoalReportDto, WhsBreakdownDto } from "@/types/api";

export type ChangeVerdict = NonNullable<DashboardDto["scoring_average_verdict"]>;

export interface BestRound {
  roundId: string | null;
  score: number;
  toPar: number | null;
  course: string | null;
  date: string | null;
}

export function bestRoundFrom(dto: DashboardDto): BestRound | null {
  if (dto.best_round == null) return null;
  return {
    roundId: dto.best_round_id ?? null,
    score: dto.best_round,
    toPar: dto.best_round_to_par ?? null,
    course: dto.best_round_course ?? null,
    date: dto.best_round_date ?? null,
  };
}

export interface ScoringAverage {
  average: number | null;
  change: number | null;
  verdict: ChangeVerdict | null;
}

export function scoringAverageFrom(dto: DashboardDto): ScoringAverage {
  return {
    average: dto.scoring_average_l5 ?? null,
    change: dto.scoring_average_change ?? null,
    verdict: dto.scoring_average_verdict ?? null,
  };
}

export interface HandicapMonth {
  index: number | null;
  change: number | null;
  verdict: ChangeVerdict | null;
}

export function handicapMonthFrom(dto: DashboardDto): HandicapMonth {
  return {
    index: dto.handicap_index ?? null,
    change: dto.handicap_change.this_month ?? null,
    verdict: dto.handicap_change.this_month_verdict ?? null,
  };
}

export function hasScoreMix(mix: ScoreMix): boolean {
  return Object.values(mix).some((share) => share > 0);
}

export interface PlayedNine {
  roundId: string | null;
  date: string | null;
  courseName: string | null;
  score: number;
  par: number | null;
  courseRating: number | null;
  slopeRating: number | null;
  differential: number;
}

export interface WhsRound {
  nineDetails: {
    played: PlayedNine[];
    estimateIndex: number | null;
    expected: number | null;
  } | null;
  roundIndex: number;
  courseName: string | null;
  courseRating: number | null;
  slopeRating: number | null;
  score: number | null;
  differential: number | null;
  used: boolean;
}

export interface WhsBreakdown {
  rows: WhsRound[];
  windowSize: number;
  countUsed: number;
  adjustment: number;
  diffAvg: number | null;
  hasRatedRounds: boolean;
}

export function whsFrom(dto: WhsBreakdownDto): WhsBreakdown {
  return {
    rows: dto.rows.map((row) => ({
      nineDetails: row.nine_details ? {
        estimateIndex: row.nine_details.estimate_index,
        expected: row.nine_details.expected,
        played: row.nine_details.played.map((part) => ({
          roundId: part.round_id,
          date: part.date,
          courseName: part.course_name,
          score: part.score,
          par: part.par,
          courseRating: part.course_rating,
          slopeRating: part.slope_rating,
          differential: part.differential,
        })),
      } : null,
      roundIndex: row.round_index,
      courseName: row.course_name,
      courseRating: row.course_rating,
      slopeRating: row.slope_rating,
      score: row.score,
      differential: row.differential,
      used: row.used,
    })),
    windowSize: dto.window_size,
    countUsed: dto.count_used,
    adjustment: dto.adjustment,
    diffAvg: dto.diff_avg,
    hasRatedRounds: dto.has_rated_rounds,
  };
}

export interface GoalProgress {
  target: number;
  progressPct: number | null;
  onTrack: boolean;
}

export function goalProgress(scoringGoal: number | null | undefined, report: GoalReportDto | null): GoalProgress | null {
  if (scoringGoal == null) return null;
  return {
    target: scoringGoal,
    progressPct: report?.progress_pct ?? null,
    onTrack: report?.on_track ?? false,
  };
}
