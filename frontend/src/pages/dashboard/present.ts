import {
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
import type { BestRound, PlayedNine, WhsRound } from "./model";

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

export function goalStatusLabel(onTrack: boolean): string {
  return onTrack ? "On track" : "Not yet";
}

export function goalSeasonLine(onTrack: boolean, seasonRounds: number): string {
  return `${goalStatusLabel(onTrack)} · ${seasonRounds} ${pluralNoun(seasonRounds, "round")} this season`;
}

export function courseLabelForWhs(row: WhsRound): string {
  return row.courseName ? formatCourseName(row.courseName) : `Round ${row.roundIndex}`;
}

export function ratingLabelForWhs(row: WhsRound | PlayedNine): string | null {
  return teeRatingLabel({ course_rating: row.courseRating, slope_rating: row.slopeRating });
}

export function scoreAndRatingForWhs(row: WhsRound): string {
  return [row.score != null ? String(row.score) : "—", ratingLabelForWhs(row)].filter(Boolean).join(" · ");
}

export function differentialLabel(value: number | null): string {
  return value != null ? formatSigned(value) : "—";
}

export function windowFillLabel(windowSize: number): string {
  return `${windowSize} of 20`;
}

export function adjustmentLabel(adjustment: number): string | null {
  if (adjustment === 0) return null;
  return adjustment > 0 ? `+${adjustment}` : String(adjustment);
}

export function whsContextNote(countUsed: number): string {
  if (!countUsed) return "You need three completed differentials to establish an index.";
  return `We look at up to 20 of your most recent differentials and use the best ${countUsed} to calculate your index.`;
}

export function playedNineLabel(part: PlayedNine): string {
  const rating = ratingLabelForWhs(part) ?? (part.par != null ? `par ${part.par}` : null);
  return [part.courseName && formatCourseName(part.courseName), formatDayShort(part.date), `Score ${part.score}`, rating]
    .filter(Boolean).join(" · ");
}
