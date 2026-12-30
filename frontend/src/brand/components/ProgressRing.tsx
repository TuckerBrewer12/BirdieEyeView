import { cn } from "@/brand/cn";
import { tokens } from "@/brand/theme";
import { formatPercent } from "@/domain/format";

interface ProgressRingProps {
  value: number | null;
  thick?: boolean;
  label: string;
  className?: string;
}

const G = tokens.chart.progressRing;

export function ProgressRing({ value, thick = false, label, className }: ProgressRingProps) {
  const pct = Math.min(100, Math.max(0, value ?? 0));
  const circumference = 2 * Math.PI * G.radius;
  const centre = G.size / 2;
  const stroke = thick ? G.strokeThick : G.stroke;

  return (
    <div data-slot="progress-ring" className={cn("relative shrink-0", className)}>
      <svg viewBox={`0 0 ${G.size} ${G.size}`} role="img" aria-label={`${label}: ${formatPercent(pct)}`} className="size-full">
        <circle cx={centre} cy={centre} r={G.radius} fill="none" stroke={tokens.color.chart.grid} strokeWidth={stroke} />
        {pct > 0 && (
          <circle
            cx={centre}
            cy={centre}
            r={G.radius}
            fill="none"
            stroke={tokens.color.primary}
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={`${(circumference * pct) / 100} ${circumference}`}
            transform={`rotate(-90 ${centre} ${centre})`}
          />
        )}
      </svg>
      {value != null && (
        <span
          aria-hidden
          className="absolute inset-0 flex items-center justify-center text-body font-bold text-foreground tabular-nums md:text-body-lg"
        >
          {formatPercent(pct)}
        </span>
      )}
    </div>
  );
}
