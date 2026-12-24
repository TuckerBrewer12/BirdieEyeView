import { cn } from "@/brand/cn";
import { tokens } from "@/brand/theme";

const T = tokens.chart.tally;
const PER_GROUP = 5;

interface TallyMarksProps {
  marks: boolean[];
  className?: string;
}

function groupsOf(marks: boolean[]): boolean[][] {
  return Array.from({ length: Math.ceil(marks.length / PER_GROUP) }, (_, i) =>
    marks.slice(i * PER_GROUP, (i + 1) * PER_GROUP),
  );
}

function markPath(place: number): string {
  if (place === PER_GROUP - 1) {
    return `M${T.stroke} ${T.height - T.slashDrop}L${T.width - T.stroke} ${T.slashDrop}`;
  }
  return `M${T.step / 2 + T.stroke / 2 + place * T.step} ${T.stroke}V${T.height - T.stroke}`;
}

function TallyMarks({ marks, className }: TallyMarksProps) {
  const worked = marks.filter(Boolean).length;
  return (
    <div
      data-slot="tally-marks"
      role="img"
      aria-label={`${worked} worked, ${marks.length - worked} failed`}
      className={cn("flex flex-wrap gap-x-2.5 gap-y-2", className)}
    >
      {groupsOf(marks).map((group, g) => (
        <svg key={g} viewBox={`0 0 ${T.width} ${T.height}`} width={T.width} height={T.height} aria-hidden>
          {group.map((ok, place) => (
            <path
              key={place}
              data-slot="tally-mark"
              data-worked={ok}
              d={markPath(place)}
              fill="none"
              strokeWidth={T.stroke}
              strokeLinecap="round"
              className={ok ? "stroke-status-success" : "stroke-status-danger"}
            />
          ))}
        </svg>
      ))}
    </div>
  );
}

export { TallyMarks };
