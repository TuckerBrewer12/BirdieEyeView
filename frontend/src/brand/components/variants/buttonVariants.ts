import { cva } from "class-variance-authority";
import { focusRing } from "./focusRing";

const buttonVariants = cva(
  [
    "group/button inline-flex shrink-0 items-center justify-center rounded-card border border-transparent text-body-lg font-semibold whitespace-nowrap transition-all outline-none select-none active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-40 data-disabled:pointer-events-none data-disabled:opacity-40 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/wash dark:aria-invalid:ring-destructive/recessed [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
    focusRing,
  ],
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary-hover",
        outline:
          "border-input bg-card text-foreground hover:border-foreground aria-expanded:border-foreground",
        secondary:
          "bg-secondary text-secondary-foreground hover:bg-secondary-hover aria-expanded:bg-secondary aria-expanded:text-secondary-foreground",
        ghost:
          "hover:bg-muted hover:text-foreground aria-expanded:bg-muted aria-expanded:text-foreground dark:hover:bg-muted/half",
        destructive:
          "bg-destructive text-status-danger-on-base hover:bg-destructive-hover",
        grouped:
          "rounded-none bg-transparent text-foreground hover:bg-muted aria-expanded:bg-muted focus-visible:-outline-offset-(--brand-ring-width) dark:hover:bg-muted/half",
        onPrimary:
          "border-primary-foreground/half bg-transparent text-primary-foreground hover:bg-primary-foreground/tint",
        link: "text-primary underline-offset-4 decoration-2 hover:underline",
        linkMuted: "text-muted-foreground transition-colors hover:text-primary",
      },
      size: {
        default:
          "h-11 gap-2 px-3.5 md:h-10 has-data-[icon=inline-end]:pr-3 has-data-[icon=inline-start]:pl-3",
        sm: "h-10 gap-1.5 rounded-lg px-2.5 text-body md:h-8 has-data-[icon=inline-end]:pr-2 has-data-[icon=inline-start]:pl-2 [&_svg:not([class*='size-'])]:size-3.5",
        lg: "h-11 gap-2 rounded-xl px-5 has-data-[icon=inline-end]:pr-4 has-data-[icon=inline-start]:pl-3",
        icon: "size-11 md:size-10",
        "icon-sm": "size-10 rounded-lg md:size-8",
        "icon-lg": "size-11 rounded-xl",
        "icon-lg-label": "size-11 rounded-xl md:w-auto md:gap-1.5 md:px-5",
      },
      /* Declared after size so the radius here wins the twMerge. */
      shape: {
        default: "",
        pill: "rounded-full",
      },
    },
    compoundVariants: [
      {
        variant: ["link", "linkMuted"],
        className: "h-auto gap-1.5 p-0 text-body md:h-auto [&_svg:not([class*='size-'])]:size-3.5",
      },
    ],
    defaultVariants: {
      variant: "default",
      size: "default",
      shape: "default",
    },
  },
);

export { buttonVariants };
