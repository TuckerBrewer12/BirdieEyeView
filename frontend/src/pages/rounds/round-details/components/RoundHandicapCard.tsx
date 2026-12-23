import { Card, StatDelta, StatValue } from "@/brand";
import type { HandicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ handicap }: { handicap: HandicapAfterFigure }) {
  return (
    <Card data-slot="round-handicap" className="min-h-16 shrink-0 flex-row items-center self-start px-4 py-3 md:self-auto">
      <span className="flex flex-col">
        <span className="text-body text-muted-foreground">Handicap after this round</span>
        <span className="flex items-baseline gap-2">
          <StatValue className="font-bold">{handicap.index}</StatValue>
          <StatDelta direction={handicap.direction} tone={handicap.verdict} className="font-semibold">
            {handicap.amount}
          </StatDelta>
        </span>
      </span>
    </Card>
  );
}
