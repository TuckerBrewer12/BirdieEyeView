import { Card, CardAction, CardContent, CardHeader, CardTitle, StatDelta, StatValue, ToggleGroup, ToggleGroupItem } from "@/brand";
import { cn } from "@/brand/cn";
import { useRoundComparisonViewModel } from "./useRoundComparisonViewModel";

interface RoundComparisonSectionProps {
  userId: string;
  roundId: string;
  className?: string;
}

const COLUMN = "w-18 px-0 text-right";

export function RoundComparisonSection({ userId, roundId, className }: RoundComparisonSectionProps) {
  const viewModel = useRoundComparisonViewModel(userId, roundId);
  if (!viewModel.show) return null;
  const headline = viewModel.headline;

  return (
    <Card data-slot="round-comparison" size="lg" className={className}>
      <CardHeader>
        <div className="flex min-w-0 flex-col gap-0.5">
          <CardTitle level={2} className="text-body font-medium text-foreground-secondary">
            {viewModel.title}
          </CardTitle>
          {headline && (
            <div data-slot="comparison-headline" className="flex flex-wrap items-baseline gap-x-2.5">
              <StatValue size="lg">{headline.value}</StatValue>
              <span className="text-subhead font-normal text-muted-foreground">vs {headline.average}</span>
              <StatDelta direction={headline.direction} tone={headline.verdict} className="text-subhead">
                {headline.amount}
              </StatDelta>
            </div>
          )}
        </div>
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
            <table className="w-full table-fixed border-collapse text-body-lg">
              <thead>
                <tr className="text-body-sm font-semibold text-muted-foreground">
                  <th scope="col" className="pb-2 text-left font-semibold">
                    <span className="sr-only">Figure</span>
                  </th>
                  <th scope="col" className={cn(COLUMN, "pb-2 font-semibold")}>
                    This round
                  </th>
                  <th scope="col" className={cn(COLUMN, "pb-2 font-semibold")}>
                    Average
                  </th>
                  <th scope="col" className={cn(COLUMN, "pb-2 font-semibold")}>
                    Difference
                  </th>
                </tr>
              </thead>
              <tbody>
                {viewModel.rows.map((row) => (
                  <tr key={row.metric} className="border-t border-border">
                    <th scope="row" className="truncate py-3 text-left font-normal text-foreground">
                      {row.label}
                    </th>
                    <td className={cn(COLUMN, "py-3 font-bold text-foreground")}>{row.value}</td>
                    <td className={cn(COLUMN, "py-3 text-muted-foreground")}>{row.average}</td>
                    <td className={cn(COLUMN, "py-3")}>
                      <StatDelta direction={row.direction} tone={row.verdict} glyph={false} className="text-body-lg font-semibold">
                        {row.difference}
                      </StatDelta>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        )}
      </CardContent>
    </Card>
  );
}
