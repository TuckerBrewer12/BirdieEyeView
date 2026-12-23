import { Card, StatTile } from "@/brand";
import type { HandicapAfterRound } from "@/domain";
import { handicapAfterFigure } from "../roundDetailModel";

export function RoundHandicapCard({ effect }: { effect: HandicapAfterRound }) {
  const figure = handicapAfterFigure(effect);
  return (
    <Card data-slot="round-handicap" className="min-h-16 shrink-0 self-start px-4 py-3 md:self-auto">
      <StatTile
        layout="strip"
        label="Handicap after this round"
        value={figure.index}
        delta={figure.amount}
        direction={figure.direction}
        tone={figure.verdict}
      />
    </Card>
  );
}
