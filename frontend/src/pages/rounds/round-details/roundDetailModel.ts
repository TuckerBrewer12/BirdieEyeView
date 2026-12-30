import type { RoundComparisonDto } from "@/types/api";
import { formatOneDecimal, formatSigned, formatTwoDecimals } from "@/domain/format";
import { formatHandicapIndex, moveOf, type HandicapAfterRound, type Round } from "@/domain";
import { formatCourseHandicap } from "@/domain/handicap";

export type ComparisonWindow = RoundComparisonDto["windows"][number]["window"];
type ComparisonMetric = RoundComparisonDto["windows"][number]["metrics"][number]["metric"];
type ComparisonVerdict = NonNullable<RoundComparisonDto["windows"][number]["metrics"][number]["verdict"]>;

export const COMPARISON_WINDOWS: readonly { value: ComparisonWindow; label: string; against: string }[] = [
  { value: "l5", label: "Last 5", against: "your last 5" },
  { value: "l20", label: "Last 20", against: "your last 20" },
  { value: "all", label: "All", against: "all your rounds" },
];

const METRIC_LABELS: Record<ComparisonMetric, string> = {
  score: "Score",
  putts: "Putts",
  greens: "Greens hit",
  three_putts: "3-putts",
  putts_per_gir: "Putts / GIR",
  scrambling: "Scrambling",
};

const HUNDREDTHS: ReadonlySet<ComparisonMetric> = new Set(["putts_per_gir"]);

export interface ComparisonRow {
  metric: ComparisonMetric;
  label: string;
  value: string;
  average: string;
  difference: string;
  verdict: ComparisonVerdict;
  direction: "up" | "down" | "flat";
}

export interface ComparisonHeadline {
  value: string;
  average: string;
  amount: string;
  verdict: ComparisonVerdict;
  direction: "up" | "down" | null;
}

export interface ComparisonWindowRows {
  rounds: number;
  headline: ComparisonHeadline | null;
  rows: ComparisonRow[];
}

function figure(value: number | null, metric: ComparisonMetric, fixed: boolean): string {
  if (value == null) return "—";
  if (HUNDREDTHS.has(metric)) return formatTwoDecimals(value);
  return fixed ? formatOneDecimal(value) : String(value);
}

export function comparisonFrom(dto: RoundComparisonDto): Partial<Record<ComparisonWindow, ComparisonWindowRows>> {
  const windows: Partial<Record<ComparisonWindow, ComparisonWindowRows>> = {};
  for (const window of dto.windows) {
    const rows: ComparisonRow[] = [];
    let headline: ComparisonHeadline | null = null;
    for (const metric of window.metrics) {
      if (metric.difference == null || metric.verdict == null) continue;
      if (metric.metric === "score") {
        const move = moveOf(metric.difference);
        headline = {
          value: figure(metric.value, metric.metric, false),
          average: figure(metric.average, metric.metric, true),
          amount: move.amount,
          verdict: metric.verdict,
          direction: move.direction,
        };
        continue;
      }
      rows.push({
        metric: metric.metric,
        label: METRIC_LABELS[metric.metric],
        value: figure(metric.value, metric.metric, false),
        average: figure(metric.average, metric.metric, true),
        difference: formatSigned(metric.difference, HUNDREDTHS.has(metric.metric) ? 2 : 1),
        verdict: metric.verdict,
        direction: metric.difference > 0 ? "up" : metric.difference < 0 ? "down" : "flat",
      });
    }
    windows[window.window] = { rounds: window.rounds, headline, rows };
  }
  return windows;
}

export interface SummaryFigure {
  label: string;
  value: string;
  unit?: string;
  highlight?: boolean;
}

export function summaryFigures(round: Round): SummaryFigure[] {
  return [
    {
      label: round.courseHandicap != null ? `Net · hcp ${formatCourseHandicap(round.courseHandicap)}` : "Net",
      value: round.netScore?.toString() ?? "—",
    },
    { label: "Putts", value: round.putts?.toString() ?? "—" },
    {
      label: "Greens",
      value: round.gir?.toString() ?? "—",
      unit: round.gir != null ? `/${round.holesPlayed}` : undefined,
      highlight: round.gir != null,
    },
  ];
}

export interface HandicapAfterFigure {
  index: string;
  direction: "up" | "down" | null;
  amount: string;
  verdict: "good" | "bad";
}

export function handicapAfterFigure(effect: HandicapAfterRound): HandicapAfterFigure {
  const move = moveOf(effect.change);
  return {
    index: formatHandicapIndex(effect.index),
    direction: move.direction,
    amount: move.amount,
    verdict: move.direction === "up" ? "bad" : "good",
  };
}
