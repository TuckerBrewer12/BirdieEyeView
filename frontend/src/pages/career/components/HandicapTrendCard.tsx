import {
  Card,
  CardContent,
  CardHeader,
  EmptyNote,
  HandicapTrendChart,
  StatNote,
  StatTile,
} from "@/brand";
import { formatHandicapIndex, type RoundTrendPoint } from "@/domain";
import { pluralize } from "@/domain/format";
import { HANDICAP_LABEL } from "../present";

interface HandicapTrendCardProps {
  trend: RoundTrendPoint[];
  handicapIndex: number | null;
  empty: string;
  compact?: boolean;
  className?: string;
}

export function HandicapTrendCard({
  trend,
  handicapIndex,
  empty,
  compact = false,
  className,
}: HandicapTrendCardProps) {
  return (
    <Card data-slot="handicap-trend-card" className={className}>
      <CardHeader>
        <div className="flex items-end justify-between gap-3">
          <StatTile
            layout="strip"
            className="min-w-0"
            label={HANDICAP_LABEL}
            value={formatHandicapIndex(handicapIndex)}
            size={compact ? "card" : "hero"}
          />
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
