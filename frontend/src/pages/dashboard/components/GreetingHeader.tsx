import { Card, PageTitle, RowButton, Sparkline, StatValue } from "@/brand";
import { formatHandicapIndex } from "@/domain";
import type { HandicapMonth } from "../model";
import { MoveDelta } from "./MoveDelta";

interface GreetingHeaderProps {
  greeting: string;
  name: string;
  handicap: HandicapMonth;
  handicapLine: (number | null)[];
  onHandicapClick: () => void;
  compact?: boolean;
}

export function GreetingHeader({ greeting, name, handicap, handicapLine, onHandicapClick, compact = false }: GreetingHeaderProps) {
  const handicapCard = <HandicapCard handicap={handicap} handicapLine={handicapLine} onClick={onHandicapClick} />;

  if (compact) {
    return (
      <div data-slot="greeting-header" className="flex items-center justify-between gap-3 pl-1">
        <div className="min-w-0">
          <div className="text-sm text-muted-foreground">{greeting}</div>
          <PageTitle size="figure">{name}</PageTitle>
        </div>
        {handicapCard}
      </div>
    );
  }

  return (
    <div data-slot="greeting-header" className="flex items-center justify-between gap-6">
      <PageTitle size="heading" className="min-w-0">{`${greeting}, ${name}`}</PageTitle>
      {handicapCard}
    </div>
  );
}

function HandicapCard({
  handicap,
  handicapLine,
  onClick,
}: {
  handicap: HandicapMonth;
  handicapLine: (number | null)[];
  onClick: () => void;
}) {
  const index = formatHandicapIndex(handicap.index);

  return (
    <Card
      render={<RowButton aria-label={`Handicap ${index}. Open the breakdown`} onClick={onClick} />}
      interactive
      className="min-h-16 shrink-0 flex-row items-center gap-3 py-3 pr-3.5 pl-4"
    >
      <span className="flex flex-col">
        <span className="text-body-sm text-muted-foreground">Handicap</span>
        <span className="flex items-baseline gap-1.5">
          <StatValue size="card-sm">{index}</StatValue>
          <MoveDelta change={handicap.change} verdict={handicap.verdict} className="font-semibold" />
        </span>
      </span>
      <Sparkline size="mini" series={[{ values: handicapLine, tone: "index" }]} />
    </Card>
  );
}
