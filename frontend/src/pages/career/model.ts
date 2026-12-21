import { buildRadarData, handicapPointsFrom, shapeFrom, type RadarEntry, type RoundTrendPoint, type ScoreMix } from "@/domain";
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
  | "lowest-nine"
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

export type TotalKind =
  | "rounds"
  | "birdies"
  | "eagles"
  | "pars"
  | "bogeys"
  | "doubles"
  | "triples"
  | "quads"
  | "gir"
  | "three-putts"
  | "hole-in-ones";

export interface CareerTotal {
  kind: TotalKind;
  value: number;
}

type ThresholdKind = "score-break" | "putt-break" | "gir-break" | "nine-gir-break";
type FirstKind = "under-par" | "nine-under-par" | "first-eagle" | "hole-in-one";

export type Milestone = ({ kind: ThresholdKind; threshold: number } | { kind: FirstKind }) & {
  achieved: boolean;
  roundId: string | null;
};

export interface RecordsAndMilestones {
  records: CareerRecord[];
  scoring: Milestone[];
  newRecords: number | null;
  putting: Milestone[];
  gir: Milestone[];
}

export interface CareerWindowFigures extends RecordsAndMilestones {
  handicapTrend: RoundTrendPoint[];
  totals: CareerTotal[];
  nineHoles: RecordsAndMilestones;
}

export interface Career {
  roundCount: number;
  holesPlayed: number;
  handicapIndex: number | null;
  scoreMix: ScoreMix;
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

function totalsFrom(a: Achievements, timeWindow: CareerWindow): CareerTotal[] {
  if (timeWindow === "lifetime") {
    const t = a.career_totals.lifetime;
    return [
      { kind: "rounds", value: t.total_rounds_played },
      { kind: "birdies", value: t.total_birdies },
      { kind: "eagles", value: t.total_eagles },
      { kind: "pars", value: t.total_pars },
      { kind: "bogeys", value: t.total_bogeys },
      { kind: "doubles", value: t.total_double_bogeys },
      { kind: "gir", value: t.total_gir },
      { kind: "three-putts", value: t.total_3_putts },
      { kind: "hole-in-ones", value: t.total_hole_in_ones },
    ];
  }
  const t = a.career_totals.one_year;
  return [
    { kind: "rounds", value: t.rounds_played },
    { kind: "birdies", value: t.birdies },
    { kind: "eagles", value: t.eagles },
    { kind: "gir", value: t.gir },
    { kind: "three-putts", value: t.three_putts },
    { kind: "doubles", value: t.double_bogeys },
    { kind: "triples", value: t.triple_bogeys },
    { kind: "quads", value: t.quad_bogeys_plus },
    { kind: "hole-in-ones", value: t.hole_in_ones },
  ];
}

type ThresholdRow = Achievements["round_milestones"]["lifetime"]["score_breaks"][number];
type FirstRow = readonly [FirstKind, MilestoneAchievementDto | null | undefined];

function thresholdMilestones(rows: ThresholdRow[], kind: ThresholdKind, timeWindow: CareerWindow): Milestone[] {
  return rows.map((row) => ({
    kind,
    threshold: row.threshold,
    achieved: reached(row.achievement, timeWindow),
    roundId: row.achievement?.round_id ?? null,
  }));
}

function scoringMilestones(
  breaks: ThresholdRow[],
  underParPosition: number,
  underPar: FirstRow,
  firsts: FirstRow[],
  timeWindow: CareerWindow,
): Milestone[] {
  const first = ([kind, achievement]: FirstRow): Milestone => ({
    kind,
    achieved: reached(achievement, timeWindow),
    roundId: achievement?.round_id ?? null,
  });
  const all = [
    ...thresholdMilestones(breaks.slice(0, underParPosition), "score-break", timeWindow),
    first(underPar),
    ...thresholdMilestones(breaks.slice(underParPosition), "score-break", timeWindow),
    ...firsts.map(first),
  ];
  return timeWindow === "lifetime" ? all : all.filter((milestone) => milestone.achieved);
}

function nineHoleRecordsFrom(a: Achievements, timeWindow: CareerWindow): CareerRecord[] {
  const records = a.nine_holes.records[timeWindow];
  const events = a.nine_holes.records_events[timeWindow];
  return [
    { kind: "lowest-nine", value: records.lowest_nine ?? null, event: eventFrom(events.lowest_nine) },
    { kind: "most-birdies", value: records.most_birdies_in_nine ?? null, event: eventFrom(events.most_birdies_in_nine) },
    { kind: "most-gir", value: records.most_gir_in_nine ?? null, event: eventFrom(events.most_gir_in_nine) },
    { kind: "fewest-putts", value: records.fewest_putts_in_nine ?? null, event: eventFrom(events.fewest_putts_in_nine) },
  ];
}

function nineHolesFrom(a: Achievements, timeWindow: CareerWindow): RecordsAndMilestones {
  const m = a.nine_holes.milestones.lifetime;
  return {
    records: nineHoleRecordsFrom(a, timeWindow),
    scoring: scoringMilestones(
      m.score_breaks,
      m.under_par_position,
      ["nine-under-par", m.first_nine_under_par],
      [],
      timeWindow,
    ),
    newRecords:
      timeWindow === "lifetime" ? null : a.nine_holes.milestones.one_year.new_personal_records_achieved_count,
    putting: thresholdMilestones(m.putt_breaks, "putt-break", timeWindow),
    gir: thresholdMilestones(m.gir_breaks, "nine-gir-break", timeWindow),
  };
}

function windowFrom(a: Achievements, trend: RoundTrendPoint[], timeWindow: CareerWindow): CareerWindowFigures {
  const m = a.round_milestones.lifetime;
  return {
    handicapTrend: timeWindow === "lifetime" ? trend : trend.filter((point) => point.inWindow),
    records: recordsFrom(a, timeWindow),
    totals: totalsFrom(a, timeWindow),
    scoring: scoringMilestones(
      m.score_breaks,
      m.under_par_position,
      ["under-par", m.first_round_under_par],
      [
        ["first-eagle", m.first_eagle],
        ["hole-in-one", m.first_hole_in_one],
      ],
      timeWindow,
    ),
    newRecords: timeWindow === "lifetime" ? null : a.round_milestones.one_year.new_personal_records_achieved_count,
    putting: thresholdMilestones(a.putting_milestones.lifetime.putt_breaks, "putt-break", timeWindow),
    gir: thresholdMilestones(a.gir_milestones.lifetime.gir_breaks, "gir-break", timeWindow),
    nineHoles: nineHolesFrom(a, timeWindow),
  };
}

export function careerFrom(dto: AnalyticsDto): Career {
  const a = dto.notable_achievements;
  const trend = handicapPointsFrom(dto);
  return {
    roundCount: dto.kpis.total_rounds,
    holesPlayed: a.career_totals.lifetime.total_holes_played,
    handicapIndex: dto.kpis.handicap_index ?? null,
    scoreMix: dto.score_mix,
    profile: buildRadarData(shapeFrom(dto.kpis, dto.scoring_by_par)).filter((entry) => entry.hasData),
    windowDays: a.window_days,
    windows: {
      lifetime: windowFrom(a, trend, "lifetime"),
      one_year: windowFrom(a, trend, "one_year"),
    },
  };
}
