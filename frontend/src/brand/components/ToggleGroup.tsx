import * as React from "react";
import { Toggle as TogglePrimitive } from "@base-ui/react/toggle";
import { ToggleGroup as ToggleGroupPrimitive } from "@base-ui/react/toggle-group";
import { cn } from "@/brand/cn";
import { toggleVariants } from "./variants";

type ToggleLook = "segmented" | "boxed" | "chips";

const ToggleGroupContext = React.createContext<{ fill: boolean; look: ToggleLook }>({
  fill: false,
  look: "segmented",
});

type ToggleGroupProps = ToggleGroupPrimitive.Props & {
  fill?: boolean;
  look?: ToggleLook;
};

function ToggleGroup({
  className,
  fill = false,
  look = "segmented",
  children,
  ...props
}: ToggleGroupProps) {
  const chips = look === "chips";
  const boxed = look === "boxed";
  return (
    <ToggleGroupPrimitive
      data-slot="toggle-group"
      className={cn(
        chips && "flex flex-wrap items-center gap-2",
        boxed && "flex items-center gap-0.5 rounded-xl bg-muted p-1",
        look === "segmented" && "flex h-10 items-center gap-0.5 rounded-full bg-muted p-chip",
        fill ? "w-full" : "w-fit",
        className,
      )}
      {...props}
    >
      <ToggleGroupContext.Provider value={{ fill, look }}>{children}</ToggleGroupContext.Provider>
    </ToggleGroupPrimitive>
  );
}

function ToggleGroupItem({ className, children, ...props }: TogglePrimitive.Props) {
  const { fill, look } = React.useContext(ToggleGroupContext);

  return (
    <TogglePrimitive
      data-slot="toggle-group-item"
      className={cn(
        look === "chips" && toggleVariants({ variant: "chip" }),
        look === "boxed" && toggleVariants({ variant: "boxed" }),
        look === "segmented" && toggleVariants({ variant: "segmented" }),
        fill ? "min-w-0 flex-1 basis-0" : "shrink-0",
        className,
      )}
      {...props}
    >
      {children}
    </TogglePrimitive>
  );
}

export { ToggleGroup, ToggleGroupItem };
