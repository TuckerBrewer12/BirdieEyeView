import { cn } from "@/brand/cn";
import { toParLabel, toParPillClass } from "@/brand/theme";

const SIZE = {
  row: "w-10 py-0.5 text-center text-body-sm",
  "row-lg": "inline-flex h-7 min-w-10 items-center justify-center px-2.5 text-body-lg",
  sm: "px-2 py-0.5 text-body-sm",
  md: "px-2.5 py-0.5 text-body",
  lg: "px-3 py-1 text-body-lg",
  xl: "inline-flex h-5 min-w-7.5 items-center justify-center px-1.75 text-body-sm font-semibold md:h-8 md:min-w-pill-xl md:px-3 md:text-subhead md:font-bold",
} as const;

const GROUND = {
  page: "bg-background",
  muted: "bg-muted",
} as const;

function ToParPill({
  toPar,
  size = "sm",
  ground = "page",
  className,
}: {
  toPar: number | null;
  size?: keyof typeof SIZE;
  ground?: keyof typeof GROUND;
  className?: string;
}) {
  return (
    <span
      data-slot="to-par-pill"
      className={cn(
        "shrink-0 rounded-full font-semibold",
        SIZE[size],
        toParPillClass(toPar) ?? [GROUND[ground], "text-muted-foreground"],
        className,
      )}
    >
      {toParLabel(toPar) ?? "—"}
    </span>
  );
}

export { ToParPill };
