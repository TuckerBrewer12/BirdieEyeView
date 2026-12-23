import * as React from "react";
import { cn } from "@/brand/cn";

const SIZES = {
  default: { root: "gap-2.5", badge: "size-9", word: "text-xl" },
  sm: { root: "gap-2", badge: "size-8", word: "text-lg" },
} as const;

const CORNERS = [
  [3, 3, 6, 2], [23, 3, 6, 2], [3, 27, 6, 2], [23, 27, 6, 2],
  [3, 3, 2, 6], [3, 23, 2, 6], [27, 3, 2, 6], [27, 23, 2, 6],
] as const;
const CARD = [[7, 9, 18, 4], [7, 13, 1, 10], [24, 13, 1, 10], [7, 23, 18, 1]] as const;
const RING = [[14, 14, 4, 1], [13, 15, 6, 1], [12, 16, 2, 4], [18, 16, 2, 4], [13, 20, 6, 1], [14, 21, 4, 1]] as const;

function Rects({ rects, className }: { rects: readonly (readonly [number, number, number, number])[]; className: string }) {
  return rects.map(([x, y, width, height]) => (
    <rect key={`${x}-${y}-${width}-${height}`} x={x} y={y} width={width} height={height} className={className} />
  ));
}

function BrandGlyph({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="brand-mark-badge"
      className={cn("shrink-0 overflow-hidden rounded-lg bg-brand-mark-paper", className)}
      {...props}
    >
      <svg viewBox="0 0 32 32" aria-hidden className="size-full">
        <Rects rects={CORNERS} className="fill-brand-mark-ink" />
        <Rects rects={CARD} className="fill-brand-mark-ink" />
        <Rects rects={RING} className="fill-brand-mark-birdie" />
      </svg>
    </div>
  );
}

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
      <BrandGlyph className={sizing.badge} />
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

export { BrandGlyph, BrandMark };
