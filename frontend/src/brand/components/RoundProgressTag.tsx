import { cn } from "@/brand/cn";
import { holesProgress, type RoundSummary } from "@/domain";

interface RoundProgressTagProps {
  round: Pick<RoundSummary, "holesPlayed" | "format">;
  className?: string;
}

function RoundProgressTag({ round, className }: RoundProgressTagProps) {
  const progress = holesProgress(round);
  if (!progress) return null;
  return (
    <span
      data-slot="round-progress-tag"
      className={cn(
        "shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-label font-semibold whitespace-nowrap text-muted-foreground",
        className,
      )}
    >
      {progress.played}/{progress.total}
    </span>
  );
}

export { RoundProgressTag };
export type { RoundProgressTagProps };
