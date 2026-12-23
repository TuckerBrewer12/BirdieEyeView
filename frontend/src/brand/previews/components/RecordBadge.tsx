import { CircleDot, Flag, Repeat, Target } from "lucide-react";
import { RecordBadge } from "@/brand/components/RecordBadge";

const GOOD = [
  { icon: Flag, label: "Lowest score" },
  { icon: CircleDot, label: "Fewest putts" },
  { icon: Target, label: "Most GIR" },
  { icon: Repeat, label: "Most played" },
] as const;

const BAD = [
  { icon: Flag, label: "Highest score" },
  { icon: CircleDot, label: "Most putts", detail: "36 putts, the most in any of your rounds." },
  { icon: Target, label: "Fewest GIR" },
] as const;

export default function RecordBadgePreview() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        {GOOD.map(({ icon, label }) => (
          <RecordBadge key={label} icon={icon} tone="good" label={label} detail={label} />
        ))}
      </div>
      <div className="flex items-center gap-3">
        {BAD.map((badge) => (
          <RecordBadge
            key={badge.label}
            icon={badge.icon}
            tone="bad"
            label={badge.label}
            detail={"detail" in badge ? badge.detail : badge.label}
          />
        ))}
      </div>
      <div className="flex items-center gap-3">
        <RecordBadge icon={Flag} tone="good" label="Lowest score" size="sm" />
        <RecordBadge icon={Flag} tone="good" label="Lowest score" size="md" />
        <RecordBadge icon={Flag} tone="good" label="Lowest score" size="lg" />
      </div>
    </div>
  );
}
