import * as React from "react";
import { Menu } from "lucide-react";
import { cn } from "@/brand/cn";
import { NavLink, type NavItem, type RenderLink } from "@/brand/nav";
import { MoreMenu } from "./MoreMenu";
import { Sheet, SheetContent, SheetTrigger } from "./Sheet";
import type { SideNavUser } from "./SideNav";

interface BottomNavProps {
  tabs: NavItem[];
  featuredHref?: string;
  moreItems?: NavItem[];
  moreLabel?: string;
  user?: SideNavUser;
  renderLink?: RenderLink;
  label?: string;
  className?: string;
}

const tabClass =
  "group flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 text-body-sm font-medium text-foreground transition-colors data-active:font-bold data-panel-open:font-bold [&_svg]:stroke-icon [&_svg:not([class*='size-'])]:size-5";

const iconClass = "flex items-center justify-center rounded-full transition-colors";
const plainIconClass =
  "size-segment group-data-active:bg-foreground group-data-active:text-card group-data-panel-open:bg-foreground group-data-panel-open:text-card";
const featuredIconClass = "-mt-nav-lift size-11 bg-primary text-primary-foreground";

function BottomNav({
  tabs,
  featuredHref,
  moreItems = [],
  moreLabel = "More",
  user,
  renderLink,
  label = "Main",
  className,
}: BottomNavProps) {
  const [open, setOpen] = React.useState(false);
  const close = React.useCallback(() => setOpen(false), []);
  const moreActive = moreItems.some((item) => item.active);

  return (
    <nav aria-label={label} data-slot="bottom-nav" className={cn("relative", className)}>
      <div className="border-t border-border bg-card px-2 pb-safe-bottom">
        <div className="flex h-nav items-stretch pt-1.5">
          {tabs.map((item) => (
            <NavLink key={item.href} item={item} renderLink={renderLink} className={tabClass}>
              <span className={cn(iconClass, item.href === featuredHref ? featuredIconClass : plainIconClass)}>
                <item.icon aria-hidden className={item.href === featuredHref ? "size-nav-featured-icon" : undefined} />
              </span>
              <span>{item.label}</span>
            </NavLink>
          ))}
          {moreItems.length > 0 && (
            <Sheet open={open} onOpenChange={setOpen}>
              <SheetTrigger
                data-active={moreActive ? "" : undefined}
                data-panel-open={open ? "" : undefined}
                className={tabClass}
              >
                <span className={cn(iconClass, plainIconClass)}>
                  <Menu aria-hidden />
                </span>
                <span>{moreLabel}</span>
              </SheetTrigger>
              <SheetContent side="bottom" showCloseButton={false} data-slot="bottom-nav-menu">
                <MoreMenu items={moreItems} user={user} title={moreLabel} renderLink={renderLink} onNavigate={close} />
              </SheetContent>
            </Sheet>
          )}
        </div>
      </div>
    </nav>
  );
}

export { BottomNav };
export type { BottomNavProps };
