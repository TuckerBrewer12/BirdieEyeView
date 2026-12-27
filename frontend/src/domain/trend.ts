import { formatOneDecimal } from "./format";
import type { HandicapTrendRowDto, ScoreTrendRowDto } from "@/types/api";
import type { DifferentialStatus } from "./handicap";

export interface RoundTrendPoint {
  roundIndex: number;
  score: number | null;
  toPar: number | null;
  par: number | null;
  rollingAverage: number | null;
  handicapIndex: number | null;
  courseName: string | null;
  differentialStatus: DifferentialStatus;
  inWindow: boolean;
}

export interface ScoreAndHandicapTrends {
  score_trend: ScoreTrendRowDto[];
  handicap_trend: HandicapTrendRowDto[];
}

export function trendPointsFrom(trends: ScoreAndHandicapTrends | null): RoundTrendPoint[] {
  if (!trends) return [];
  const handicapByRound = byRoundId(trends.handicap_trend);
  return trends.score_trend.map((row) => pointFrom(row.round_index, row, handicapByRound.get(row.round_id)));
}

export function handicapPointsFrom(trends: ScoreAndHandicapTrends | null): RoundTrendPoint[] {
  if (!trends) return [];
  const scoreByRound = byRoundId(trends.score_trend);
  return trends.handicap_trend.map((row) => pointFrom(row.round_index, scoreByRound.get(row.round_id), row));
}

function byRoundId<Row extends { round_id: string | null }>(rows: readonly Row[]): Map<string | null, Row> {
  return new Map(rows.filter((row) => row.round_id != null).map((row) => [row.round_id, row]));
}

function pointFrom(
  roundIndex: number,
  score: ScoreTrendRowDto | undefined,
  handicap: HandicapTrendRowDto | undefined,
): RoundTrendPoint {
  return {
    roundIndex,
    score: score?.total_score ?? null,
    toPar: score?.to_par ?? null,
    par: score?.par ?? null,
    rollingAverage: score?.rolling_average ?? null,
    handicapIndex: handicap?.handicap_index ?? null,
    courseName: score?.course_name ?? null,
    differentialStatus: handicap?.differential_status ?? "unrated",
    inWindow: handicap?.in_window ?? false,
  };
}

export interface AverageLine {
  value: number;
  label: string;
}

export function averageLine(
  average: number | null | undefined,
  format: (value: number) => string = formatOneDecimal,
): AverageLine | null {
  return average != null ? { value: average, label: `Avg ${format(average)}` } : null;
}

export interface Move {
  direction: "up" | "down" | null;
  amount: string;
}

export function moveOf(change: number | null | undefined, format: (value: number) => string = formatOneDecimal): Move {
  if (change == null || change === 0) return { direction: null, amount: "" };
  return { direction: change < 0 ? "down" : "up", amount: format(Math.abs(change)) };
}
