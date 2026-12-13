import * as React from "react";
import { cn } from "@/brand/cn";

const SIZES = {
  default: { root: "gap-2.5", badge: "size-9 [&_svg]:size-5", word: "text-xl" },
  sm: { root: "gap-2", badge: "size-8 [&_svg]:size-4", word: "text-lg" },
} as const;

const TONES = {
  default: { badge: "bg-primary text-primary-foreground", word: "text-foreground" },
  rail: { badge: "bg-sidebar-foreground text-sidebar", word: "text-sidebar-foreground" },
} as const;

function PinOnGreen() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M3.5 18.5a8.5 3.25 0 1 0 17 0a8.5 3.25 0 1 0-17 0ZM11 18V3a1 1 0 0 1 2 0v15ZM13 2.75l7.5 3.5-7.5 3.5Z" />
    </svg>
  );
}

function BrandMark({
  className,
  size = "default",
  tone = "default",
  iconOnly = false,
  ...props
}: React.ComponentProps<"div"> & {
  size?: keyof typeof SIZES;
  tone?: keyof typeof TONES;
  iconOnly?: boolean;
}) {
  const sizing = SIZES[size];
  const toning = TONES[tone];

  return (
    <div
      data-slot="brand-mark"
      className={cn("inline-flex items-center", sizing.root, className)}
      {...(iconOnly ? { role: "img" as const, "aria-label": "BirdieEyeView" } : {})}
      {...props}
    >
      <div
        data-slot="brand-mark-badge"
        className={cn("flex shrink-0 items-center justify-center rounded-lg", toning.badge, sizing.badge)}
      >
        <PinOnGreen />
      </div>
      {!iconOnly && (
        <span data-slot="brand-mark-word" className={cn("font-bold tracking-title", toning.word, sizing.word)}>
          BirdieEyeView
        </span>
      )}
    </div>
  );
}

export { BrandMark };
