import type { ReactNode } from "react";
import { cn } from "@/brand/cn";

interface StatusTagProps {
  children: ReactNode;
  className?: string;
}

function StatusTag({ children, className }: StatusTagProps) {
  return (
    <span
      data-slot="status-tag"
      className={cn(
        "inline-flex shrink-0 items-center rounded-full border border-primary bg-card px-2 text-label font-bold text-primary",
        className,
      )}
    >
      {children}
    </span>
  );
}

export { StatusTag };
export type { StatusTagProps };
