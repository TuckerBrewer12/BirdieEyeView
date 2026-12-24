import * as React from "react";
import { type VariantProps } from "class-variance-authority";
import { CircleAlert, CircleCheck, Info, TriangleAlert, type LucideIcon } from "lucide-react";
import { cn } from "@/brand/cn";
import { Button } from "./Button";
import { alertVariants } from "./variants";

type AlertVariantProps = VariantProps<typeof alertVariants>;
type AlertTone = NonNullable<AlertVariantProps["tone"]>;

// Each tone carries its own icon, so the kind of banner reads without relying on colour.
const TONE_ICON: Record<AlertTone, LucideIcon> = {
  info: Info,
  success: CircleCheck,
  warning: TriangleAlert,
  danger: CircleAlert,
};

function Alert({
  className,
  tone,
  variant,
  role,
  iconClassName,
  children,
  ...props
}: React.ComponentProps<"div"> & {
  tone: AlertTone;
  variant?: AlertVariantProps["variant"];
  iconClassName?: string;
}) {
  const Icon = TONE_ICON[tone];
  return (
    <div
      data-slot="alert"
      role={role ?? (tone === "danger" ? "alert" : "status")}
      className={cn(alertVariants({ tone, variant }), className)}
      {...props}
    >
      <Icon aria-hidden data-slot="alert-icon" className={iconClassName} />
      {children}
    </div>
  );
}

function AlertTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-title"
      className={cn(
        "font-semibold group-has-[>svg]/alert:col-start-2 [&_a]:underline [&_a]:underline-offset-2",
        className,
      )}
      {...props}
    />
  );
}

function AlertDescription({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-description"
      className={cn(
        "leading-snug text-pretty group-has-[>svg]/alert:col-start-2 [&_a]:underline [&_a]:underline-offset-2 [&_p:not(:last-child)]:mb-4",
        className,
      )}
      {...props}
    />
  );
}

function AlertAction({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-action"
      className={cn(
        "mt-1 justify-self-start group-has-[>svg]/alert:col-start-2",
        "md:col-start-2 md:row-span-2 md:row-start-1 md:mt-0 md:self-center md:justify-self-end md:group-has-[>svg]/alert:col-start-3",
        className,
      )}
      {...props}
    />
  );
}

function AlertRetry({
  onClick,
  disabled,
  children = "Retry",
}: {
  onClick: () => void;
  disabled?: boolean;
  children?: React.ReactNode;
}) {
  return (
    <div
      data-slot="alert-action"
      data-retry=""
      className="col-start-2 row-span-2 row-start-1 self-center justify-self-end group-has-[>svg]/alert:col-start-3"
    >
      <Button variant="outline" disabled={disabled} onClick={onClick}>
        {children}
      </Button>
    </div>
  );
}

export { Alert, AlertTitle, AlertDescription, AlertAction, AlertRetry };
