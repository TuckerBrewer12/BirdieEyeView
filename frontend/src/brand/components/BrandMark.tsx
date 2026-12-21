import * as React from "react";
import { cn } from "@/brand/cn";
import { tokens } from "@/brand/theme";

const SIZES = {
  default: { root: "gap-2.5", badge: "size-9", word: "text-xl" },
  sm: { root: "gap-2", badge: "size-8", word: "text-lg" },
} as const;

const ICON = {
  tile: "M7 0H25A7 7 0 0 1 32 7V25A7 7 0 0 1 25 32H7A7 7 0 0 1 0 25V7A7 7 0 0 1 7 0Z",
  frame:
    "M3 3H9V5H5V9H3Z M23 3H29V9H27V5H23Z M3 23H5V27H9V29H3Z M27 23H29V29H23V27H27Z M7 9H25V24H7Z M8 13H24V23H8Z",
  birdie: "M14 14H18V15H14Z M13 15H19V16H13Z M12 16H14V20H12Z M18 16H20V20H18Z M13 20H19V21H13Z M14 21H18V22H14Z",
};

function BrandMark({
  className,
  size = "default",
  iconOnly = false,
  ...props
}: React.ComponentProps<"div"> & {
  size?: keyof typeof SIZES;
  iconOnly?: boolean;
}) {
  const sizing = SIZES[size];

  return (
    <div
      data-slot="brand-mark"
      className={cn("inline-flex items-center", sizing.root, className)}
      {...(iconOnly ? { role: "img" as const, "aria-label": "BirdieEyeView" } : {})}
      {...props}
    >
      <svg data-slot="brand-mark-badge" viewBox="0 0 32 32" aria-hidden className={cn("shrink-0", sizing.badge)}>
        <path d={ICON.tile} fill={tokens.appIcon.tile} />
        <path d={ICON.frame} fill={tokens.appIcon.frame} fillRule="evenodd" />
        <path d={ICON.birdie} fill={tokens.appIcon.birdie} />
      </svg>
      {!iconOnly && (
        <span
          data-slot="brand-mark-word"
          className={cn("font-bold tracking-title text-foreground", sizing.word)}
        >
          BirdieEyeView
        </span>
      )}
    </div>
  );
}

export { BrandMark };
