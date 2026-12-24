import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/brand/cn";

// gold: a solid tag for something reached, like a goal. outline: a quiet tag for a label, like the next milestone.
type StatusTagTone = "gold" | "outline";

const TONE: Record<StatusTagTone, string> = {
  gold: "gap-1 bg-score-eagle-base px-2.5 py-0.5 text-body text-score-eagle-on-base",
  outline: "border border-primary bg-card px-2 text-label text-primary",
};

interface StatusTagProps {
  icon?: LucideIcon;
  tone?: StatusTagTone;
  children: ReactNode;
  className?: string;
}

function StatusTag({ icon: Icon, tone = "gold", children, className }: StatusTagProps) {
  return (
    <span
      data-slot="status-tag"
      data-tone={tone}
      className={cn("inline-flex shrink-0 items-center rounded-full font-bold whitespace-nowrap", TONE[tone], className)}
    >
      {Icon && <Icon aria-hidden className="size-3.5 stroke-icon-active" />}
      {children}
    </span>
  );
}

export { StatusTag };
export type { StatusTagProps, StatusTagTone };
