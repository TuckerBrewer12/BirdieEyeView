import { Card, StatDelta, StatLabel, StatValue } from "@/brand";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect }: { effect: HandicapAfterRound }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className="min-h-16 shrink-0 self-end gap-1 px-4 py-2.5 md:self-auto">
      <StatLabel tone="quiet">Handicap after this round</StatLabel>
      <div className="flex items-baseline gap-2">
        <StatValue size="md" className="font-bold">
          {figure.index}
        </StatValue>
        <StatDelta direction={figure.direction} tone={figure.verdict}>
          {figure.amount}
        </StatDelta>
      </div>
    </Card>
  );
}
