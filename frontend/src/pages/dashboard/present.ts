import {
  formatCount,
  formatCourseName,
  formatDayShort,
  formatSigned,
  formatWeekday,
  pluralNoun,
  scoreKindNoun,
  type RoundSummary,
  type ScoreKind,
} from "@/domain";
import { teeRatingLabel } from "@/domain/course";
import type { UserDto } from "@/types/api";
import type { AppCounts, BestRound, WhsRound } from "./model";

export const FIRST_ROUND = {
  title: "Scan your first round",
  detail: "Take a photo of a scorecard, or type it in by hand. Every hole goes into your handicap, averages and trends.",
  action: "Scan a scorecard",
} as const;

export function firstNameOf(user: UserDto | null): string {
  return user?.name?.split(" ")[0] ?? "Golfer";
}

export function greetingFor(now: Date = new Date()): string {
  const hour = now.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

export function lastRoundLabel(date: string | null, { weekday }: { weekday: boolean }): string {
  const day = weekday ? formatWeekday(date, { year: false }) : formatDayShort(date);
  return day ? `Last round · ${day}` : "Last round";
}

export function ninesAndTee(round: RoundSummary): string {
  const tee = round.teeBox ? round.teeBox.charAt(0).toUpperCase() + round.teeBox.slice(1) : null;
  return [round.frontNine.total, round.backNine.total, tee].filter((part) => part != null).join(" · ");
}

export function countNoun(kind: ScoreKind, count: number): string {
  return scoreKindNoun(kind, count).toLowerCase();
}

export function bestWhere(best: BestRound): string {
  return [best.course ? formatCourseName(best.course) : null, formatDayShort(best.date)].filter(Boolean).join(" · ");
}

export function bestLabel(best: BestRound | null): string {
  return best?.course ? `Best · ${formatCourseName(best.course)}` : "Best";
}

export function courseLabelForWhs(row: WhsRound): string {
  return row.courseName ? formatCourseName(row.courseName) : `Round ${row.roundIndex}`;
}

export function ratingLabelForWhs(row: WhsRound): string | null {
  return teeRatingLabel({ course_rating: row.courseRating, slope_rating: row.slopeRating });
}

export function scoreAndRatingForWhs(row: WhsRound): string {
  return [row.score != null ? String(row.score) : "—", ratingLabelForWhs(row)].filter(Boolean).join(" · ");
}

export function differentialLabel(value: number | null): string {
  return value != null ? formatSigned(value) : "—";
}

export function adjustmentLabel(adjustment: number): string | null {
  if (adjustment === 0) return null;
  return adjustment > 0 ? `+${adjustment}` : String(adjustment);
}

export function whsContextNote(countUsed: number): string {
  return `The World Handicap System uses your best ${countUsed || "N"} ${pluralNoun(countUsed || 2, "differential")} from the last 20 rounds. Differentials measure how well you played relative to the course difficulty.`;
}

export function userFacts(counts: AppCounts): { label: string; value: string }[] {
  return [
    { label: "Verified email", value: formatCount(counts.verified) },
    { label: "New, last 30 days", value: formatCount(counts.newLast30Days) },
    { label: "Saved a round", value: formatCount(counts.savedARound) },
    { label: "Saved one, last 30 days", value: formatCount(counts.savedARoundLast30Days) },
  ];
}

export function tallyNote(counts: AppCounts): string {
  const since = formatDayShort(counts.scansCountedSince);
  if (since == null) return "The first scan adds the first mark.";
  const hidden = counts.scansWorked + counts.scansFailed - counts.recentScans.length;
  return hidden > 0 ? `Counting since ${since}. Showing the last ${counts.recentScans.length}.` : `Counting since ${since}.`;
}
