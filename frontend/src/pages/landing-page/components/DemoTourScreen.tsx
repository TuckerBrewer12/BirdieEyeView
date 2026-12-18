import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { AppShell, BottomNav, SideNav, useFromBreakpoint } from "@/brand";
import { tokens } from "@/brand/theme";
import { initialsOf, navigationFor } from "@/app/navigation";
import { AnalyticsPage } from "../../analytics/AnalyticsPage";
import { DashboardDesktopLayout } from "../../dashboard/components/DashboardDesktopLayout";
import { DashboardMobileLayout } from "../../dashboard/components/DashboardMobileLayout";
import { HandicapBreakdownSheet } from "../../dashboard/components/HandicapBreakdownSheet";
import { useDashboardPageViewModel } from "../../dashboard/useDashboardPageViewModel";
import { demoGolfer } from "../demoGolfer";
import { DEMO_GOLFER_ID, demoRepository } from "../demoRepository";
import { TOUR_WIDTH, type TourScreen } from "./demoTour";

const DEMO_MOTION = tokens.motion.demo;

const demoQueries = new QueryClient({
  defaultOptions: { queries: { staleTime: Infinity, gcTime: Infinity, retry: false } },
});

const DEMO_USER = {
  name: demoGolfer.profile.name ?? "",
  initials: initialsOf(demoGolfer.profile.name ?? null),
  detail: demoGolfer.profile.email,
};

const PATH: Record<TourScreen, string> = {
  dashboard: "/",
  handicap: "/",
  analytics: "/analytics",
  profile: "/analytics",
};

interface Point {
  x: number;
  y: number;
}

interface FrameScale {
  scale: number;
  height: number;
}

function useFrameScale(ref: RefObject<HTMLElement | null>, width: number): FrameScale {
  const [frame, setFrame] = useState<FrameScale>({ scale: 0, height: 0 });
  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    const measure = () => {
      const scale = box.clientWidth / width;
      setFrame({ scale, height: scale > 0 ? box.clientHeight / scale : 0 });
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => observer.disconnect();
  }, [ref, width]);
  return frame;
}

function isHandicapButton(button: HTMLElement): boolean {
  const name = button.getAttribute("aria-label") ?? button.textContent ?? "";
  return name.startsWith("Handicap") && button.offsetParent !== null;
}

function useHandicapCentre(ref: RefObject<HTMLElement | null>, active: boolean, scale: number): Point | null {
  const [centre, setCentre] = useState<Point | null>(null);
  useLayoutEffect(() => {
    const frame = ref.current;
    if (!active || !frame || scale <= 0) return;
    const button = Array.from(frame.querySelectorAll<HTMLElement>("button")).find(isHandicapButton);
    if (!button) return;
    const at = button.getBoundingClientRect();
    const origin = frame.getBoundingClientRect();
    setCentre({
      x: (at.left + at.width / 2 - origin.left) / scale,
      y: (at.top + at.height / 2 - origin.top) / scale,
    });
  }, [ref, active, scale]);
  return active ? centre : null;
}

function HandicapTap({ at }: { at: Point }) {
  return (
    <div
      data-slot="demo-tap"
      style={{ "--tap-x": `${at.x}px`, "--tap-y": `${at.y}px` } as CSSProperties}
      className="absolute top-(--tap-y) left-(--tap-x) z-60 -translate-x-1/2 -translate-y-1/2"
    >
      <motion.div
        initial={{ scale: DEMO_MOTION.tap.reachScale, opacity: 0 }}
        animate={{
          scale: [DEMO_MOTION.tap.reachScale, DEMO_MOTION.tap.pressScale, 1],
          opacity: [0, 1, 0.9],
        }}
        transition={{ duration: DEMO_MOTION.tap.duration, ease: "easeOut" }}
        className="size-12 rounded-full border-2 border-primary bg-primary/wash shadow-card"
      />
    </div>
  );
}

function DashboardScreen({ sheetOpen }: { sheetOpen: boolean }) {
  const wide = useFromBreakpoint("md");
  const vm = useDashboardPageViewModel(DEMO_GOLFER_ID, demoRepository);
  if (!vm.loaded) return null;
  return (
    <>
      {wide ? <DashboardDesktopLayout vm={vm} /> : <DashboardMobileLayout vm={vm} />}
      <HandicapBreakdownSheet
        contained
        open={sheetOpen}
        onClose={vm.closeHandicapSheet}
        handicapIndex={vm.handicap.index}
        handicapChange={vm.handicap.change}
        handicapVerdict={vm.handicap.verdict}
        whs={vm.whs}
      />
    </>
  );
}

function ScreenContent({ screen }: { screen: TourScreen }) {
  if (screen === "dashboard" || screen === "handicap") {
    return <DashboardScreen sheetOpen={screen === "handicap"} />;
  }
  return (
    <AnalyticsPage
      key={screen}
      userId={DEMO_GOLFER_ID}
      tab={screen === "profile" ? "profile" : "scoring"}
      repository={demoRepository}
    />
  );
}

function DemoShell({ screen, children }: { screen: TourScreen; children: ReactNode }) {
  const nav = navigationFor(PATH[screen]);
  return (
    <AppShell
      sideNav={<SideNav items={nav.side} secondaryItems={nav.sideFooter} user={DEMO_USER} />}
      bottomNav={<BottomNav tabs={nav.tabs} featuredHref="/scan" moreItems={nav.more} user={DEMO_USER} />}
    >
      {children}
    </AppShell>
  );
}

export default function DemoTourScreen({ screen, tapping = false }: { screen: TourScreen; tapping?: boolean }) {
  const wide = useFromBreakpoint("md");
  const width = wide ? TOUR_WIDTH.wide : TOUR_WIDTH.narrow;
  const boxRef = useRef<HTMLDivElement>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const { scale, height } = useFrameScale(boxRef, width);
  const tap = useHandicapCentre(frameRef, tapping, scale);

  return (
    <QueryClientProvider client={demoQueries}>
      <div ref={boxRef} data-slot="demo-tour-screen" data-screen={screen} inert className="absolute inset-0 overflow-hidden">
        <div
          ref={frameRef}
          style={{ "--frame-w": `${width}px`, "--frame-h": `${height}px`, "--frame-scale": scale } as CSSProperties}
          className="relative h-(--frame-h) w-(--frame-w) origin-top-left scale-(--frame-scale) overflow-hidden bg-background"
        >
          <DemoShell screen={screen}>
            <ScreenContent screen={screen} />
          </DemoShell>
          {tap && <HandicapTap at={tap} />}
        </div>
      </div>
    </QueryClientProvider>
  );
}
