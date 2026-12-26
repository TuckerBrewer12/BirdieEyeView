import { cn } from "@/brand/cn";
import type { RoundFormat } from "@/domain";

interface RoundFormatTagProps {
  format: RoundFormat | null;
  className?: string;
}

function RoundFormatTag({ format, className }: RoundFormatTagProps) {
  if (format !== 9) return null;
  return (
    <span
      data-slot="round-format-tag"
      className={cn(
        "shrink-0 rounded-full bg-muted px-1.5 py-0.5 text-label font-semibold whitespace-nowrap text-muted-foreground",
        className,
      )}
    >
      9 holes
    </span>
  );
}

export { RoundFormatTag };
export type { RoundFormatTagProps };
