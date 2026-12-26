import { cn } from "@/brand/cn";

interface Column {
  key: string;
  value: number;
  marked?: boolean;
  label?: string;
}

interface ColumnReference {
  value: number;
  label: string;
}

interface ColumnBarsProps {
  columns: Column[];
  max?: number;
  ticks?: readonly number[];
  reference?: ColumnReference | null;
  "aria-label": string;
  className?: string;
}

function ColumnBars({ columns, max, ticks, reference, "aria-label": ariaLabel, className }: ColumnBarsProps) {
  const tickList = ticks ?? [];
  const axis = tickList.length > 0;
  const top = axis ? Math.max(...tickList) : (max ?? Math.max(0, ...columns.map((column) => column.value)));
  const share = (value: number) => `${top > 0 ? (Math.max(0, Math.min(value, top)) / top) * 100 : 0}%`;
  const labelled = columns.some((column) => column.label != null);
  const shownReference = axis && reference && reference.value >= 0 && reference.value <= top ? reference : null;
  return (
    <div data-slot="column-bars" role="img" aria-label={ariaLabel} className={cn("flex flex-col gap-1.5", className)}>
      <div className={cn("relative", axis && "ml-7")}>
        {tickList.map((tick) => (
          <div
            key={tick}
            aria-hidden
            data-slot="column-bars-tick"
            className="absolute inset-x-0 border-t border-chart-grid"
            style={{ bottom: share(tick) }}
          >
            <span className="absolute top-0 -left-7 w-5 -translate-y-1/2 text-right text-label text-chart-axis tabular-nums">
              {tick}
            </span>
          </div>
        ))}
        <div className="relative flex h-columns items-end gap-1">
          {columns.map((column) => (
            <div
              key={column.key}
              className={cn(
                "min-h-1 flex-1 rounded-t-sm rounded-b-bar",
                column.marked ? "bg-score-bogey-base" : "bg-chart-bar",
              )}
              style={{ height: share(column.value) }}
            />
          ))}
        </div>
        {shownReference && (
          <div
            aria-hidden
            data-slot="column-bars-reference"
            className="absolute inset-x-0 border-t border-dashed border-chart-axis"
            style={{ bottom: share(shownReference.value) }}
          >
            <span className="absolute right-0 bottom-full mb-0.5 rounded-sm bg-card px-1 text-body-sm font-bold text-chart-axis tabular-nums">
              {shownReference.label}
            </span>
          </div>
        )}
      </div>
      {labelled && (
        <div aria-hidden className={cn("flex gap-1", axis && "ml-7")}>
          {columns.map((column, i) => (
            <span
              key={column.key}
              className={cn(
                "flex-1 text-center text-label text-muted-foreground",
                axis && "min-w-0 whitespace-nowrap",
                axis && i === 0 && "text-left",
              )}
            >
              {column.label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

export { ColumnBars };
export type { Column, ColumnBarsProps, ColumnReference };
