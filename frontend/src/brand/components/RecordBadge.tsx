import { Popover } from "@base-ui/react/popover";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/brand/cn";
import { tokens } from "@/brand/theme";
import { focusRing } from "./variants/focusRing";

type RecordBadgeTone = "good" | "bad";
type RecordBadgeSize = "sm" | "md" | "lg";

const TONE: Record<RecordBadgeTone, string> = {
  good: "bg-primary text-primary-foreground",
  bad: "bg-destructive text-status-danger-on-base",
};

const SIZE: Record<RecordBadgeSize, string> = {
  sm: "size-badge-sm [&_svg]:size-3.5",
  md: "size-7 [&_svg]:size-3.5",
  lg: "size-8 [&_svg]:size-4",
};

interface RecordBadgeProps {
  icon: LucideIcon;
  tone: RecordBadgeTone;
  label: string;
  detail?: string;
  size?: RecordBadgeSize;
  className?: string;
}

function RecordBadge({ icon: Icon, tone, label, detail, size = "md", className }: RecordBadgeProps) {
  const look = cn(
    "inline-flex shrink-0 items-center justify-center rounded-full [&_svg]:stroke-icon-active",
    TONE[tone],
    SIZE[size],
    className,
  );
  if (detail == null) {
    return (
      <span aria-hidden data-slot="record-badge" data-tone={tone} className={look}>
        <Icon />
      </span>
    );
  }
  return (
    <Popover.Root>
      <Popover.Trigger
        data-slot="record-badge"
        data-tone={tone}
        aria-label={label}
        className={cn(look, "cursor-pointer outline-none", focusRing)}
      >
        <Icon aria-hidden />
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Positioner
          side="top"
          sideOffset={tokens.popover.offset}
          collisionPadding={tokens.popover.edge}
          className="z-50"
        >
          <Popover.Popup
            data-slot="record-badge-detail"
            className="max-w-60 rounded-xl border border-border bg-card px-3 py-2.5 text-body-sm text-card-foreground shadow-card outline-none"
          >
            <Popover.Title className="font-bold text-card-foreground">{label}</Popover.Title>
            <Popover.Description className="mt-0.5 text-muted-foreground">{detail}</Popover.Description>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  );
}

export { RecordBadge };
export type { RecordBadgeProps, RecordBadgeTone };
