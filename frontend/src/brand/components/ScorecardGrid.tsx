import type { ReactNode } from "react";
import { cn } from "@/brand/cn";

export interface ScorecardGridHole {
  hole: number;
}

export interface ScorecardGridNine<H extends ScorecardGridHole> {
  holes: readonly H[];
}

export interface ScorecardRow<H extends ScorecardGridHole, N extends ScorecardGridNine<H>> {
  key: string;
  label: ReactNode;
  className?: string;
  labelClassName?: string;
  wideOnly?: boolean;
  cell: (hole: H) => ReactNode;
  isCheck?: (hole: H) => boolean;
  nine?: (nine: N) => ReactNode;
  tot?: ReactNode;
  totalClassName?: string;
}

interface ScorecardGridProps<H extends ScorecardGridHole, N extends ScorecardGridNine<H>> {
  nines: readonly N[];
  nineLabel: (nine: N) => string;
  withTot: boolean;
  rows: readonly ScorecardRow<H, N>[];
  size?: "default" | "lg" | "pick";
  className?: string;
}

const SIZE = {
  default: {
    label: "pl-3 text-label",
    labelColumn: "w-14 md:w-18",
    totalColumn: "w-10",
    holeRow: "h-8 text-label font-semibold text-foreground-secondary",
  },
  lg: {
    label: "pl-3 text-body-lg md:pl-4",
    labelColumn: "w-21 md:w-scorecard-label",
    totalColumn: "w-10 md:w-13",
    holeRow: "h-scorecard-row text-body-lg font-bold text-foreground",
  },
  pick: {
    label: "pl-3 text-body-lg",
    labelColumn: "w-12",
    totalColumn: "w-9",
    holeRow: "h-scorecard-row text-body-lg font-bold text-foreground",
  },
} as const;

const LABEL = "text-left font-semibold whitespace-nowrap";
const TOTAL = "bg-background p-0 text-center font-semibold";

export function ScorecardGrid<H extends ScorecardGridHole, N extends ScorecardGridNine<H>>({
  nines,
  nineLabel,
  withTot,
  rows,
  size = "default",
  className,
}: ScorecardGridProps<H, N>) {
  const sized = SIZE[size];
  const total = (key: string, content: ReactNode, extra?: string) => (
    <td key={key} className={cn(TOTAL, extra)}>
      {content}
    </td>
  );

  return (
    <table data-slot="scorecard-grid" className={cn("w-full table-fixed border-collapse", className)}>
      <colgroup>
        <col className={sized.labelColumn} />
        {nines.flatMap((nine, i) => [
          ...nine.holes.map((hole) => <col key={hole.hole} />),
          <col key={`total-${i}`} className={sized.totalColumn} />,
        ])}
        {withTot && <col className={sized.totalColumn} />}
      </colgroup>
      <tbody className="divide-y divide-border border-b border-border">
        <tr className={cn("bg-background", sized.holeRow)}>
          <th scope="row" className={cn(LABEL, sized.label)}>
            Hole
          </th>
          {nines.flatMap((nine, i) => [
            ...nine.holes.map((hole) => (
              <td key={hole.hole} className="p-0 text-center">
                {hole.hole}
              </td>
            )),
            total(`nine-${i}`, nineLabel(nine)),
          ])}
          {withTot && total("tot", "Tot")}
        </tr>
        {rows.map((row) => (
          <tr key={row.key} className={cn(row.wideOnly && "hidden md:table-row", row.className)}>
            <th scope="row" className={cn(LABEL, sized.label, row.labelClassName)}>
              {row.label}
            </th>
            {nines.flatMap((nine, i) => [
              ...nine.holes.map((hole) => (
                <td key={hole.hole} data-check={row.isCheck?.(hole) || undefined} className="p-0 text-center">
                  {row.cell(hole)}
                </td>
              )),
              total(`nine-${i}`, row.nine?.(nine), row.totalClassName),
            ])}
            {withTot && total("tot", row.tot, row.totalClassName)}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
