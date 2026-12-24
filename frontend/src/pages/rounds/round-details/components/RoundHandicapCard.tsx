import { Card, StatDelta, StatLabel, StatValue } from "@/brand";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect }: { effect: HandicapAfterRound }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className="shrink-0 gap-1 px-3 py-2 md:min-h-16 md:px-4 md:py-2.5">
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
