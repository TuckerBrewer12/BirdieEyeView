import { Card, StatDelta, StatLabel, StatValue } from "@/brand";
import { cn } from "@/brand/cn";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect, className }: { effect: HandicapAfterRound; className?: string }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className={cn("shrink-0 gap-1 px-3 py-2 md:min-h-16 md:px-4 md:py-2.5", className)}>
      <StatLabel tone="quiet" className="whitespace-nowrap">Updated handicap</StatLabel>
      <div className="flex items-baseline gap-2">
        <StatValue size="md" className="text-xl font-bold md:text-2xl">
          {figure.index}
        </StatValue>
        <StatDelta direction={figure.direction} tone={figure.verdict}>
          {figure.amount}
        </StatDelta>
      </div>
    </Card>
  );
}
