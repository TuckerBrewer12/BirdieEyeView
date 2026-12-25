import { buildRadarData, shapeFrom, trendPointsFrom, type RadarEntry, type RoundTrendPoint } from "@/domain";
import { playedScoreKinds, scoreCountsFromTotals, type ScoreKind } from "@/domain/score";
import type { AnalyticsFilters } from "@/domain/analyticsFilters";
import type { AnalyticsDto, MilestoneAchievementDto, MilestoneEventDto, NotableAchievementsDto } from "@/types/api";

export const CAREER_FILTERS: AnalyticsFilters = { limit: 500, timeframe: "all", courseId: "all" };

export const CAREER_WINDOWS = ["lifetime", "one_year"] as const;
export type CareerWindow = (typeof CAREER_WINDOWS)[number];

export const MILESTONE_GROUPS = ["scoring", "putting", "gir"] as const;
export type MilestoneGroup = (typeof MILESTONE_GROUPS)[number];

export interface CareerEvent {
  date: string;
  course: string;
  roundId: string | null;
}

export type RecordKind =
  | "lowest-round"
  | "most-birdies"
  | "most-gir"
  | "fewest-putts"
  | "birdie-streak"
  | "par-streak";

export interface CareerRecord {
  kind: RecordKind;
  value: number | null;
  event: CareerEvent | null;
}

export type TotalKind = "rounds" | "gir" | "three-putts";

export interface CareerTotal {
  kind: TotalKind;
  value: number;
}

export interface ScoreMixRow {
  kind: ScoreKind;
  count: number;
  share: number;
}

export interface CareerScoreMix {
  window: CareerWindow;
  holes: number;
  rows: ScoreMixRow[];
}

export type Milestone = (
  | { kind: "score-break" | "putt-break" | "gir-break"; threshold: number }
  | { kind: "under-par" | "first-eagle" | "hole-in-one" }
) & { achieved: boolean; roundId: string | null };

export interface CareerWindowFigures {
  handicapTrend: RoundTrendPoint[];
  peakIndex: number | null;
  records: CareerRecord[];
  scoreMix: CareerScoreMix;
  totals: CareerTotal[];
  holeInOnes: number;
  scoring: Milestone[];
  newRecords: number | null;
  putting: Milestone[];
  gir: Milestone[];
  next: Record<MilestoneGroup, Milestone | null>;
}

export interface Career {
  roundCount: number;
  holesPlayed: number;
  handicapIndex: number | null;
  profile: RadarEntry[];
  windowDays: number;
  windows: Record<CareerWindow, CareerWindowFigures>;
}

type Achievements = NotableAchievementsDto;

function eventFrom(event: MilestoneEventDto | null | undefined): CareerEvent | null {
  return event ? { date: event.date, course: event.course, roundId: event.round_id ?? null } : null;
}

function reached(achievement: MilestoneAchievementDto | null | undefined, timeWindow: CareerWindow): boolean {
  return timeWindow === "lifetime" ? achievement != null : achievement?.in_window === true;
}

function recordsFrom(a: Achievements, timeWindow: CareerWindow): CareerRecord[] {
  const scoring = a.scoring_records[timeWindow];
  const scoringEvents = a.scoring_records_events[timeWindow];
  const streaks = a.best_performance_streaks[timeWindow];
  const streakEvents = a.best_performance_streaks_events[timeWindow];
  return [
    { kind: "lowest-round", value: scoring.lowest_round ?? null, event: eventFrom(scoringEvents.lowest_round) },
    {
      kind: "most-birdies",
      value: scoring.most_birdies_in_round ?? null,
      event: eventFrom(scoringEvents.most_birdies_in_round),
    },
    { kind: "most-gir", value: scoring.most_gir_in_round ?? null, event: eventFrom(scoringEvents.most_gir_in_round) },
    {
      kind: "fewest-putts",
      value: scoring.fewest_putts_in_round ?? null,
      event: eventFrom(scoringEvents.fewest_putts_in_round),
    },
    {
      kind: "birdie-streak",
      value: streaks.longest_birdie_streak,
      event: eventFrom(streakEvents.longest_birdie_streak),
    },
    { kind: "par-streak", value: streaks.longest_par_streak, event: eventFrom(streakEvents.longest_par_streak) },
  ];
}

function scoreMixRows(counts: Record<ScoreKind, number>): ScoreMixRow[] {
  const played = playedScoreKinds(counts);
  const holes = played.reduce((sum, row) => sum + row.count, 0);
  return played.map((row) => ({ ...row, share: (row.count / holes) * 100 }));
}

function lifetimeScoreMix(a: Achievements): CareerScoreMix {
  const t = a.career_totals.lifetime;
  return {
    window: "lifetime",
    holes: t.total_holes_played,
    rows: scoreMixRows(scoreCountsFromTotals(t)),
  };
}

function totalsFrom(a: Achievements, timeWindow: CareerWindow): CareerTotal[] {
  if (timeWindow === "lifetime") {
    const t = a.career_totals.lifetime;
    return [
      { kind: "rounds", value: t.total_rounds_played },
      { kind: "gir", value: t.total_gir },
      { kind: "three-putts", value: t.total_3_putts },
    ];
  }
  const t = a.career_totals.one_year;
  return [
    { kind: "rounds", value: t.rounds_played },
    { kind: "gir", value: t.gir },
    { kind: "three-putts", value: t.three_putts },
  ];
}

function holeInOnesFrom(a: Achievements, timeWindow: CareerWindow): number {
  return timeWindow === "lifetime" ? a.career_totals.lifetime.total_hole_in_ones : a.career_totals.one_year.hole_in_ones;
}

type ThresholdRow = Achievements["round_milestones"]["lifetime"]["score_breaks"][number];

function scoringMilestones(a: Achievements, timeWindow: CareerWindow): Milestone[] {
  const m = a.round_milestones.lifetime;
  const breaks = (rows: ThresholdRow[]): Milestone[] =>
    rows.map((row) => ({
      kind: "score-break",
      threshold: row.threshold,
      achieved: reached(row.achievement, timeWindow),
      roundId: row.achievement?.round_id ?? null,
    }));
  const first = (
    kind: "under-par" | "first-eagle" | "hole-in-one",
    achievement: MilestoneAchievementDto | null | undefined,
  ): Milestone => ({ kind, achieved: reached(achievement, timeWindow), roundId: achievement?.round_id ?? null });
  const all = [
    ...breaks(m.score_breaks.slice(0, m.under_par_position)),
    first("under-par", m.first_round_under_par),
    ...breaks(m.score_breaks.slice(m.under_par_position)),
    first("first-eagle", m.first_eagle),
    first("hole-in-one", m.first_hole_in_one),
  ];
  return timeWindow === "lifetime" ? all : all.filter((milestone) => milestone.achieved);
}

function thresholdMilestones(rows: ThresholdRow[], kind: "putt-break" | "gir-break", timeWindow: CareerWindow): Milestone[] {
  return rows.map((row) => ({
    kind,
    threshold: row.threshold,
    achieved: reached(row.achievement, timeWindow),
    roundId: row.achievement?.round_id ?? null,
  }));
}

function peakOf(trend: RoundTrendPoint[]): number | null {
  const known = trend.flatMap((point) => (point.handicapIndex != null ? [point.handicapIndex] : []));
  return known.length > 0 ? Math.max(...known) : null;
}

function nextFor(milestones: Milestone[], timeWindow: CareerWindow): Milestone | null {
  return timeWindow === "lifetime" ? (milestones.find((milestone) => !milestone.achieved) ?? null) : null;
}

function windowFrom(a: Achievements, trend: RoundTrendPoint[], timeWindow: CareerWindow): CareerWindowFigures {
  const scoring = scoringMilestones(a, timeWindow);
  const putting = thresholdMilestones(a.putting_milestones.lifetime.putt_breaks, "putt-break", timeWindow);
  const gir = thresholdMilestones(a.gir_milestones.lifetime.gir_breaks, "gir-break", timeWindow);
  const handicapTrend = timeWindow === "lifetime" ? trend : trend.filter((point) => point.inWindow);
  return {
    handicapTrend,
    peakIndex: peakOf(handicapTrend),
    records: recordsFrom(a, timeWindow),
    scoreMix: lifetimeScoreMix(a),
    totals: totalsFrom(a, timeWindow),
    holeInOnes: holeInOnesFrom(a, timeWindow),
    scoring,
    newRecords: timeWindow === "lifetime" ? null : a.round_milestones.one_year.new_personal_records_achieved_count,
    putting,
    gir,
    next: {
      scoring: nextFor(scoring, timeWindow),
      putting: nextFor(putting, timeWindow),
      gir: nextFor(gir, timeWindow),
    },
  };
}

export function careerFrom(dto: AnalyticsDto): Career {
  const a = dto.notable_achievements;
  const trend = trendPointsFrom(dto);
  return {
    roundCount: dto.kpis.total_rounds,
    holesPlayed: a.career_totals.lifetime.total_holes_played,
    handicapIndex: dto.kpis.handicap_index ?? null,
    profile: buildRadarData(shapeFrom(dto.kpis, dto.scoring_by_par)).filter((entry) => entry.hasData),
    windowDays: a.window_days,
    windows: {
      lifetime: windowFrom(a, trend, "lifetime"),
      one_year: windowFrom(a, trend, "one_year"),
    },
  };
}
