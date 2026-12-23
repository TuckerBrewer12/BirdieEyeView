import * as React from "react";
import { cn } from "@/brand/cn";

function ButtonGroup({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      role="group"
      data-slot="button-group"
      className={cn(
        "inline-flex shrink-0 items-stretch gap-px overflow-hidden rounded-card border border-input bg-border",
        className,
      )}
      {...props}
    />
  );
}

export { ButtonGroup };
