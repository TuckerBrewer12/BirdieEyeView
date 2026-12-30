import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { cn } from "@/brand/cn";
import { tokens } from "@/brand/theme";
import { placeTooltip, type TooltipPlacement } from "./tooltipPlacement";

type TooltipSize = "default" | "sm";

interface ChartTooltipProps {
  id: string | number | null;
  at: { x: number; y?: number };
  size?: TooltipSize;
  className?: string;
  children: ReactNode;
}

export function ChartTooltip({ id, at, size = "default", className, children }: ChartTooltipProps) {
  return (
    <AnimatePresence>
      {id != null && (
        <PlacedTooltip key={id} at={at} size={size} className={className}>
          {children}
        </PlacedTooltip>
      )}
    </AnimatePresence>
  );
}

function PlacedTooltip({ at, size, className, children }: Omit<ChartTooltipProps, "id"> & { size: TooltipSize }) {
  const ref = useRef<HTMLDivElement>(null);
  const [place, setPlace] = useState<TooltipPlacement | null>(null);
  const { x, y } = at;

  useLayoutEffect(() => {
    const tip = ref.current;
    const box = tip?.offsetParent;
    if (!tip || !(box instanceof HTMLElement)) return;
    const measure = () =>
      setPlace(
        placeTooltip(
          { width: box.clientWidth, height: box.clientHeight },
          { width: tip.offsetWidth, height: tip.offsetHeight },
          { x, y },
          tokens.chart.tooltipGap,
        ),
      );
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(tip);
    observer.observe(box);
    return () => observer.disconnect();
  }, [x, y]);

  return (
    <motion.div
      ref={ref}
      data-slot="chart-tooltip"
      className={cn(
        "pointer-events-none absolute z-10 rounded-xl border border-border bg-card/glass shadow-card",
        size === "sm" ? "px-3 py-2 text-xs" : "px-3 py-2.5 text-body-sm",
        place == null && "invisible",
        className,
      )}
      style={place ? { left: place.left, top: place.top } : { left: 0, top: 0 }}
      initial={{ opacity: 0, scale: tokens.motion.tapScale }}
      animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: tokens.motion.tapScale }}
      transition={{ duration: tokens.motion.duration.collapse }}
    >
      {children}
    </motion.div>
  );
}
