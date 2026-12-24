import { cn } from "@/brand/cn";
import {
  Card,
  CardContent,
  CardHeader,
  EmptyNote,
  HandicapTrendChart,
  StatDelta,
  StatLabel,
  StatNote,
  StatValue,
} from "@/brand";
import { formatHandicapIndex, type RoundTrendPoint } from "@/domain";
import { pluralize } from "@/domain/format";
import { HANDICAP_LABEL, fromPeak } from "../present";

interface HandicapTrendCardProps {
  trend: RoundTrendPoint[];
  handicapIndex: number | null;
  peakIndex: number | null;
  empty: string;
  compact?: boolean;
  className?: string;
}

export function HandicapTrendCard({
  trend,
  handicapIndex,
  peakIndex,
  empty,
  compact = false,
  className,
}: HandicapTrendCardProps) {
  const drop = fromPeak(handicapIndex, peakIndex);
  return (
    <Card data-slot="handicap-trend-card" className={className}>
      <CardHeader>
        <div className="flex items-end justify-between gap-3">
          <div data-slot="stat-tile" className="flex min-w-0 flex-col gap-0.5">
            <StatLabel className="font-semibold">{HANDICAP_LABEL}</StatLabel>
            <div className="flex items-baseline gap-2.5">
              <StatValue className={cn("font-bold", compact ? "text-figure-lg" : "text-hero")}>
                {formatHandicapIndex(handicapIndex)}
              </StatValue>
              <StatDelta direction={drop ? "down" : null} tone="good">
                {drop}
              </StatDelta>
            </div>
          </div>
          <StatNote className="shrink-0">{pluralize(trend.length, "round")}</StatNote>
        </div>
      </CardHeader>
      <CardContent>
        {trend.length > 0 ? (
          <HandicapTrendChart data={trend} compact={compact} />
        ) : (
          <EmptyNote>{empty}</EmptyNote>
        )}
      </CardContent>
    </Card>
  );
}
