import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  StatDelta,
  StatValue,
  ToggleGroup,
  ToggleGroupItem,
} from "@/brand";
import { useRoundComparisonViewModel } from "./useRoundComparisonViewModel";

interface RoundComparisonSectionProps {
  userId: string;
  roundId: string;
  className?: string;
}

export function RoundComparisonSection({ userId, roundId, className }: RoundComparisonSectionProps) {
  const viewModel = useRoundComparisonViewModel(userId, roundId);
  if (!viewModel.show) return null;
  const headline = viewModel.headline;

  return (
    <Card data-slot="round-comparison" size="lg" className={className}>
      <CardHeader>
        <CardTitle level={2} className="text-subhead font-semibold">
          vs your average
        </CardTitle>
        {headline && (
          <CardDescription
            data-slot="comparison-headline"
            className="col-start-1 flex flex-wrap items-baseline gap-x-2.5 text-subhead font-normal text-muted-foreground"
          >
            <span className="text-body text-foreground-secondary">Score</span>
            <StatValue size="lg" className="font-bold">
              {headline.value}
            </StatValue>
            <span>vs {headline.average}</span>
            <StatDelta direction={headline.direction} tone={headline.verdict} className="text-subhead">
              {headline.amount}
            </StatDelta>
          </CardDescription>
        )}
        <CardAction wrap>
          <ToggleGroup
            aria-label="Compare with"
            value={[viewModel.window]}
            onValueChange={(values: string[]) => viewModel.pickWindow(values[0])}
          >
            {viewModel.windows.map((option) => (
              <ToggleGroupItem key={option.value} value={option.value}>
                {option.label}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        </CardAction>
      </CardHeader>
      <CardContent>
        {!headline && viewModel.rows.length === 0 ? (
          <p className="text-body text-muted-foreground">No earlier rounds to compare with yet.</p>
        ) : (
          viewModel.rows.length > 0 && (
            <dl className="flex flex-col text-body-lg">
              <div aria-hidden className="grid grid-cols-versus-row gap-2 pb-2 text-right text-label font-semibold text-muted-foreground">
                <span />
                <span>This round</span>
                <span>Average</span>
                <span>Diff</span>
              </div>
              {viewModel.rows.map((row) => (
                <div key={row.metric} className="grid grid-cols-versus-row items-baseline gap-2 border-t border-border py-3">
                  <dt className="truncate text-foreground">{row.label}</dt>
                  <dd className="text-right font-bold text-foreground">
                    <span className="sr-only">This round </span>
                    {row.value}
                  </dd>
                  <dd className="text-right text-muted-foreground">
                    <span className="sr-only">Average </span>
                    {row.average}
                  </dd>
                  <dd className="text-right">
                    <span className="sr-only">Difference </span>
                    <StatDelta direction={row.direction} tone={row.verdict} glyph={false} className="text-body-lg font-semibold">
                      {row.difference}
                    </StatDelta>
                  </dd>
                </div>
              ))}
            </dl>
          )
        )}
      </CardContent>
    </Card>
  );
}
