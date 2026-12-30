import { formatCount } from "@/domain/format";
import {
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyNote,
  ScoreKindLabel,
  ShareBar,
  Stat,
  StatLabel,
  StatNote,
  StatValue,
} from "@/brand";
import { cn } from "@/brand/cn";
import type { CareerScoreMix, CareerTotal } from "../model";
import { HOLE_IN_ONES, NO_HOLES_SCORED, TOTAL_LABEL, holesLabel, scoreMixAriaLabel, scoreMixFigures } from "../present";

interface TotalsCardProps {
  title: string;
  mix: CareerScoreMix;
  note: string | null;
  totals: CareerTotal[];
  holeInOnes: number;
  className?: string;
}

const FIGURE = "text-xl font-bold";
const SECTION = "grid grid-cols-3 border-t border-border pt-3.5";

export function TotalsCard({ title, mix, note, totals, holeInOnes, className }: TotalsCardProps) {
  const figures = scoreMixFigures(mix);
  return (
    <Card data-slot="totals-card" className={cn("@container", className)}>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {note == null && (
          <CardAction>
            <StatNote data-slot="totals-holes">{holesLabel(mix.holes)}</StatNote>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-3.5">
        {figures.length > 0 ? (
          <div data-slot="score-mix" className="flex flex-col gap-3.5">
            {note && <StatNote data-slot="score-mix-note">{note}</StatNote>}
            <ShareBar
              size="sm"
              aria-label={scoreMixAriaLabel(figures)}
              segments={figures.map((figure) => ({
                key: figure.kind,
                share: figure.value,
                tone: figure.kind,
                label: figure.label,
              }))}
            />
            <div className="grid grid-cols-3 gap-x-2.5 gap-y-3.5 @sm:grid-cols-5">
              {figures.map((figure) => (
                <Stat key={figure.kind} data-kind={figure.kind}>
                  <StatLabel>
                    <ScoreKindLabel kind={figure.kind} swatch="fill" ink="inherit">
                      {figure.label}
                    </ScoreKindLabel>
                  </StatLabel>
                  <div className="flex items-baseline gap-1.5">
                    <StatValue className={FIGURE}>{figure.count}</StatValue>
                    <StatNote data-slot="stat-share">{figure.share}</StatNote>
                  </div>
                </Stat>
              ))}
            </div>
          </div>
        ) : (
          <EmptyNote className="py-4">{NO_HOLES_SCORED}</EmptyNote>
        )}
        <div className={SECTION}>
          {totals.map((total, index) => (
            <Stat key={total.kind} className={cn(index > 0 && "border-l border-border pl-3.5")}>
              <StatLabel>{TOTAL_LABEL[total.kind]}</StatLabel>
              <StatValue className={FIGURE}>{formatCount(total.value)}</StatValue>
            </Stat>
          ))}
        </div>
        <div className={SECTION}>
          <Stat>
            <StatLabel>{HOLE_IN_ONES}</StatLabel>
            <StatValue className={FIGURE}>{formatCount(holeInOnes)}</StatValue>
          </Stat>
        </div>
      </CardContent>
    </Card>
  );
}
