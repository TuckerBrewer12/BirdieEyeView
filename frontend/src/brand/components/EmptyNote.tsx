import * as React from "react";
import { cn } from "@/brand/cn";

function EmptyNote({ className, ...props }: React.ComponentProps<"p">) {
  return (
    <p
      data-slot="empty-note"
      className={cn("px-4 py-8 text-center text-sm text-muted-foreground", className)}
      {...props}
    />
  );
}

/** The solid disc with a white icon that leads an empty state (Prop-11); it inverts in dark mode. */
function EmptyIcon({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <span
      aria-hidden
      data-slot="empty-icon"
      className={cn(
        "flex size-12 shrink-0 items-center justify-center rounded-full bg-foreground text-card [&_svg]:size-icon-lg [&_svg]:stroke-icon-active",
        className,
      )}
    >
      {children}
    </span>
  );
}

function EmptyCard({
  icon,
  title,
  action,
  className,
  children,
}: {
  icon: React.ReactNode;
  title?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div
      data-slot="empty-card"
      className={cn(
        "flex flex-col items-center gap-2 rounded-xl border border-border bg-card px-6 py-5 text-center",
        className,
      )}
    >
      <EmptyIcon>{icon}</EmptyIcon>
      {title != null && <h2 className="text-subhead text-foreground">{title}</h2>}
      <p className="text-sm text-foreground-secondary">{children}</p>
      {action != null && <div className="mt-1">{action}</div>}
    </div>
  );
}

export { EmptyNote, EmptyCard, EmptyIcon };
