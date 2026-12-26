import type { RadarAxis } from "@/brand";
import { formatDay, pluralNoun, type RadarEntry } from "@/domain";
import { formatCount, formatPercent, pluralize } from "@/domain/format";
import { scoreKindManyLabel, type ScoreKind } from "@/domain/score";
import {
  type CareerEvent,
  type CareerScoreMix,
  type CareerWindow,
  type Milestone,
  type MilestoneGroup,
  type RecordKind,
  type TotalKind,
} from "./model";

export function windowLabel(timeWindow: CareerWindow, windowDays: number): string {
  return timeWindow === "lifetime" ? "Lifetime" : `Last ${windowDays} days`;
}

export function totalsTitle(timeWindow: CareerWindow): string {
  return timeWindow === "lifetime" ? "Career totals" : "Year totals";
}

export interface ScoreMixFigure {
  kind: ScoreKind;
  value: number;
  label: string;
  count: string;
  share: string;
}

export function scoreMixFigures(mix: CareerScoreMix): ScoreMixFigure[] {
  return mix.rows.map((row) => ({
    kind: row.kind,
    value: row.share,
    label: scoreKindManyLabel(row.kind),
    count: formatCount(row.count),
    share: formatPercent(row.share),
  }));
}

export function scoreMixAriaLabel(figures: ScoreMixFigure[]): string {
  return `Score mix: ${figures.map((figure) => `${figure.count} ${figure.label.toLowerCase()}, ${figure.share}`).join("; ")}`;
}

export function holesLabel(holes: number): string {
  return pluralize(holes, "hole");
}

export function scoreMixNote(mix: CareerScoreMix, timeWindow: CareerWindow): string | null {
  return mix.window === timeWindow ? null : `Score mix is lifetime, across ${holesLabel(mix.holes)}`;
}

export const NO_HOLES_SCORED = "No holes scored yet";

export const HOLE_IN_ONES = "Hole-in-ones";

export const PROFILE_TITLE = "Player profile";

export const PROFILE_EMPTY = "Play a few more rounds to build your profile.";

export const RECORD_LABEL: Record<RecordKind, string> = {
  "lowest-round": "Lowest round",
  "lowest-nine": "Lowest nine",
  "most-birdies": "Most birdies",
  "most-gir": "Most GIR",
  "fewest-putts": "Fewest putts",
  "birdie-streak": "Birdie streak",
  "par-streak": "Par-or-better streak",
};

export const TOTAL_LABEL: Record<TotalKind, string> = {
  rounds: "Rounds",
  gir: "GIR",
  "three-putts": "3-putts",
};

export const MILESTONE_GROUP_LABEL: Record<MilestoneGroup, string> = {
  scoring: "Career",
  putting: "Putting",
  gir: "GIR",
};

export interface SectionTitles {
  records: string;
  milestones: Record<MilestoneGroup, string>;
  phoneMilestones: string;
}

export const EIGHTEEN_HOLE_TITLES: SectionTitles = {
  records: "Round records",
  milestones: { scoring: "Career milestones", putting: "Putting milestones", gir: "GIR milestones" },
  phoneMilestones: "Milestones",
};

export const NINE_HOLE_TITLES: SectionTitles = {
  records: "9-hole records",
  milestones: { scoring: "9-hole milestones", putting: "9-hole putting milestones", gir: "9-hole GIR milestones" },
  phoneMilestones: "9-hole milestones",
};

export function milestoneLabel(milestone: Milestone): string {
  switch (milestone.kind) {
    case "score-break":
      return `Break ${milestone.threshold}`;
    case "putt-break":
      return `Break ${milestone.threshold} putts`;
    case "gir-break":
      return `${milestone.threshold}/18 GIR`;
    case "nine-gir-break":
      return `${milestone.threshold}/9 GIR`;
    case "under-par":
      return "Round under par";
    case "nine-under-par":
      return "Nine under par";
    case "first-eagle":
      return "First eagle";
    case "hole-in-one":
      return "Hole-in-One";
  }
}

export function milestoneKey(milestone: Milestone): string {
  return "threshold" in milestone ? `${milestone.kind}-${milestone.threshold}` : milestone.kind;
}

export function eventDetail(event: CareerEvent | null): string | null {
  if (!event) return null;
  return [formatDay(event.date) ?? event.date, event.course].filter(Boolean).join(" · ");
}

export function recordValue(value: number | null): string {
  return value != null ? String(value) : "—";
}

export function newRecordsNote(count: number, windowDays: number): string {
  return `${count} new personal ${pluralNoun(count, "record")} in the last ${windowDays} days.`;
}

export function noRoundsInWindow(windowDays: number): string {
  return `No rounds in the last ${windowDays} days.`;
}

export const NO_NEW_RECORDS = "No new records yet. Keep playing!";

export const EMPTY_MESSAGE = "Play some rounds to start your career record.";

export const EMPTY_COPY = { title: "No rounds yet", scan: "Scan a scorecard" } as const;

export function profileAxes(profile: RadarEntry[]): RadarAxis[] {
  return profile.map((entry) => ({ label: entry.axis, value: entry.value, valueLabel: entry.userRaw }));
}
