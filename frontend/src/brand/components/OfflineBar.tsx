import type * as React from "react";
import { WifiOff } from "lucide-react";
import { cn } from "@/brand/cn";

function OfflineBar({ className, children, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="offline-bar"
      role="status"
      className={cn(
        "@container flex h-offline-bar items-center gap-2 bg-status-warning-base px-4 text-status-warning-on-base",
        className,
      )}
      {...props}
    >
      <WifiOff aria-hidden className="size-4 shrink-0" />
      <span className="min-w-0 flex-1 truncate text-body-sm leading-snug font-semibold @offline-line:text-body">{children}</span>
    </div>
  );
}

export { OfflineBar };
