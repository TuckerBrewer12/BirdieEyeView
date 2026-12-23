import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/brand/cn";

type StatusTagTone = "gold";

const TONE: Record<StatusTagTone, string> = {
  gold: "bg-score-eagle-base text-score-eagle-on-base",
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
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-body font-bold whitespace-nowrap",
        TONE[tone],
        className,
      )}
    >
      {Icon && <Icon aria-hidden className="size-3.5 stroke-icon-active" />}
      {children}
    </span>
  );
}

export { StatusTag };
export type { StatusTagProps, StatusTagTone };
