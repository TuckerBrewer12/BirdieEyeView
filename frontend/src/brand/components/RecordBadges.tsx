import { CircleDot, Flag, Repeat, Target, type LucideIcon } from "lucide-react";
import { cn } from "@/brand/cn";
import { RecordBadge, type RecordBadgeTone } from "@/brand/components/RecordBadge";
import type { RecordMark, RecordMarkKind } from "@/domain/records";
import { pluralize } from "@/domain/format";

interface RecordLook {
  icon: LucideIcon;
  tone: RecordBadgeTone;
  label: string;
  detail: (value: number) => string;
}

const LOOK: Record<RecordMarkKind, RecordLook> = {
  "lowest-score": { icon: Flag, tone: "good", label: "Lowest score", detail: (value) => `${value} is your best round.` },
  "highest-score": { icon: Flag, tone: "bad", label: "Highest score", detail: (value) => `${value} is your highest round.` },
  "fewest-putts": {
    icon: CircleDot,
    tone: "good",
    label: "Fewest putts",
    detail: (value) => `${value} putts, your fewest in a round.`,
  },
  "most-putts": {
    icon: CircleDot,
    tone: "bad",
    label: "Most putts",
    detail: (value) => `${value} putts, the most in any of your rounds.`,
  },
  "most-gir": {
    icon: Target,
    tone: "good",
    label: "Most GIR",
    detail: (value) => `${pluralize(value, "green")} in regulation, your most in a round.`,
  },
  "fewest-gir": {
    icon: Target,
    tone: "bad",
    label: "Fewest GIR",
    detail: (value) => `${pluralize(value, "green")} in regulation, your fewest in a round.`,
  },
  "most-played": {
    icon: Repeat,
    tone: "good",
    label: "Most played",
    detail: (value) => `Your most played course: ${pluralize(value, "round")}.`,
  },
};

interface RecordBadgesProps {
  records: readonly RecordMark[];
  className?: string;
}

function RecordBadges({ records, className }: RecordBadgesProps) {
  if (records.length === 0) return null;
  return (
    <span data-slot="record-badges" className={cn("relative z-10 inline-flex shrink-0 items-center gap-1 md:gap-1.5", className)}>
      {records.map((record) => {
        const look = LOOK[record.kind];
        return (
          <RecordBadge
            key={record.kind}
            icon={look.icon}
            tone={look.tone}
            label={look.label}
            detail={look.detail(record.value)}
            size="sm"
            className="md:size-7"
          />
        );
      })}
    </span>
  );
}

export { RecordBadges };
