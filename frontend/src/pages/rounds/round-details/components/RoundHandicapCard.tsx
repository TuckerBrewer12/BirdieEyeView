import { Card, StatTile } from "@/brand";
import { cn } from "@/brand/cn";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect, className }: { effect: HandicapAfterRound; className?: string }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className={cn("shrink-0 gap-1 px-3 py-2 md:min-h-16 md:px-4 md:py-2.5", className)}>
      <StatTile
        layout="strip"
        className="gap-1"
        label={<span className="whitespace-nowrap">Updated handicap</span>}
        value={figure.index}
        size="md"
        direction={figure.direction}
        tone={figure.verdict}
        delta={figure.amount}
      />
    </Card>
  );
}
