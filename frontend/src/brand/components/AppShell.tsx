import type * as React from "react";
import { cn } from "@/brand/cn";

interface AppShellProps extends React.ComponentProps<"div"> {
  sideNav?: React.ReactNode;
  bottomNav?: React.ReactNode;
  banner?: React.ReactNode;
}

function AppShell({ sideNav, bottomNav, banner, className, children, ...props }: AppShellProps) {
  return (
    <div
      data-slot="app-shell"
      data-banner={banner != null ? "" : undefined}
      className={cn("group/app-shell min-h-screen", className)}
      {...props}
    >
      {banner != null && (
        <div data-slot="app-shell-banner" className="sticky top-0 z-40 md:ml-rail">
          {banner}
        </div>
      )}
      {sideNav != null && (
        <div data-slot="app-shell-side" className="fixed inset-y-0 left-0 z-30 hidden w-rail md:block">
          {sideNav}
        </div>
      )}
      <main
        data-slot="app-shell-main"
        className="px-page-phone pt-10 has-data-[slot=page-header]:pt-15 pb-page-end-phone has-data-[slot=action-bar]:pb-page-end-action-bar md:ml-rail md:px-page md:pt-8 md:has-data-[slot=page-header]:pt-11 md:pb-12 md:has-data-[slot=action-bar]:pb-12 md:has-data-[pinned=always]:pb-page-end-pinned"
      >
        {children}
      </main>
      {bottomNav != null && (
        <div data-slot="app-shell-bottom" className="fixed inset-x-0 bottom-0 z-40 md:hidden">
          {bottomNav}
        </div>
      )}
    </div>
  );
}

export { AppShell };
export type { AppShellProps };
