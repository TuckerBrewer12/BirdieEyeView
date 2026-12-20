import { arc, pie, type PieArcDatum } from "d3-shape";
import { cn } from "@/brand/cn";
import { scoreFillClass, tokens } from "@/brand/theme";
import type { ScoreMix } from "@/domain/score";
import { scoreMixEntries, type ScoreMixEntry } from "./scoreMixEntries";

interface ScoreMixDonutProps {
  mix: ScoreMix;
  className?: string;
}

const { size, outer, inner, padAngle, corner } = tokens.chart.donut;
const VIEW_BOX = `${-size / 2} ${-size / 2} ${size} ${size}`;

export function ScoreMixDonut({ mix, className }: ScoreMixDonutProps) {
  const entries = scoreMixEntries(mix);
  if (entries.length === 0) return null;

  const slices = pie<ScoreMixEntry>()
    .value((entry) => entry.value)
    .sortValues(null)
    .padAngle(padAngle)(entries);
  const slice = arc<PieArcDatum<ScoreMixEntry>>().innerRadius(inner).outerRadius(outer).cornerRadius(corner);

  return (
    <div data-slot="score-mix-donut" className={cn("@container", className)}>
      <div className="flex flex-col gap-3 @legend-pair:flex-row @legend-pair:items-center">
        <svg
          viewBox={VIEW_BOX}
          role="img"
          aria-label={`Score mix: ${entries.map((entry) => `${entry.figure} ${entry.word}`).join(", ")}`}
          className="size-12 shrink-0 @legend-pair:size-16"
        >
          {slices.map((s) => (
            <path key={s.data.kind} d={slice(s) ?? ""} fill={tokens.color.score[s.data.kind].base} />
          ))}
        </svg>
        <ul aria-hidden className="grid grid-cols-1 gap-x-3 gap-y-1 text-sm font-semibold text-foreground @legend-pair:grid-cols-2">
          {entries.map((entry) => (
            <li key={entry.kind} className="flex items-center gap-1.5 whitespace-nowrap">
              <span className={cn("size-2 shrink-0 rounded-full", scoreFillClass(entry.kind))} />
              {entry.figure}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
