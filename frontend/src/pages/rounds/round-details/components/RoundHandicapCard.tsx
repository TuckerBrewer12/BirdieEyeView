import { Card, StatDelta, StatLabel, StatValue } from "@/brand";
import { cn } from "@/brand/cn";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect, className }: { effect: HandicapAfterRound; className?: string }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className={cn("min-h-16 shrink-0 self-end gap-1 px-4 py-2.5 md:self-auto", className)}>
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
