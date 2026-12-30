import { lazy, useEffect, useRef, type ComponentType } from "react";
import { useIsFetching, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { matchPath, useLocation } from "react-router-dom";
import { useAuth } from "@/context/auth";
import { queryKeys } from "@/data/queryKeys";
import { forgetOtherGolfers } from "@/data/playerCache";
import { lazyWithPreload, resolvedSynchronously } from "@/lib/lazyWithPreload";
import { keepAppShell } from "@/platform/appShell";
import { reloadOnceForNewDeploy } from "@/lib/reloadOnceForNewDeploy";
import { hasSessionToken } from "@/lib/sessionToken";
import { AnalyticsPage as AnalyticsNow } from "@/pages/analytics";
import { CareerPage as CareerNow } from "@/pages/career";
import { CourseDetailPage as CourseDetailNow, CoursesPage as CoursesNow } from "@/pages/courses";
import { DashboardPage as DashboardNow } from "@/pages/dashboard";
import { RoundDetailPage as RoundDetailNow, RoundsPage as RoundsNow } from "@/pages/rounds";
import { ScanPage as ScanNow } from "@/pages/scan";
import { SettingsPage as SettingsNow } from "@/pages/settings";
import { FriendsInboxPage as FriendsInboxNow, SocialPage as SocialNow } from "@/pages/social";

type Page = ComponentType<{ userId: string }>;

const loaders: Array<{ path: string; load: () => Promise<Page> }> = [];

function onDemand(path: string, load: () => Promise<Page>): Page {
  let loaded: Page | undefined;
  const fetchPage = () =>
    load().then((page) => {
      loaded = page;
      return page;
    });
  loaders.push({ path, load: fetchPage });
  return lazy(() => {
    if (loaded) return resolvedSynchronously(loaded);
    return fetchPage().then((page) => ({ default: page }), reloadOnceForNewDeploy);
  });
}

export const DashboardPage: Page = import.meta.env.DEV
  ? DashboardNow
  : onDemand("/", () => import("@/pages/dashboard/DashboardPage").then((m) => m.DashboardPage));
export const RoundsPage: Page = import.meta.env.DEV
  ? RoundsNow
  : onDemand("/rounds", () => import("@/pages/rounds/RoundsPage").then((m) => m.RoundsPage));
export const RoundDetailPage: Page = import.meta.env.DEV
  ? RoundDetailNow
  : onDemand("/rounds/:roundId", () =>
      import("@/pages/rounds/round-details/RoundDetailPage").then((m) => m.RoundDetailPage),
    );
export const CoursesPage: Page = import.meta.env.DEV
  ? CoursesNow
  : onDemand("/courses", () => import("@/pages/courses/CoursesPage").then((m) => m.CoursesPage));
export const CourseDetailPage: Page = import.meta.env.DEV
  ? CourseDetailNow
  : onDemand("/courses/:courseId", () =>
      import("@/pages/courses/course-details/CourseDetailPage").then((m) => m.CourseDetailPage),
    );
export const ScanPage: Page = import.meta.env.DEV
  ? ScanNow
  : onDemand("/scan", () => import("@/pages/scan/ScanPage").then((m) => m.ScanPage));
export const AnalyticsPage: Page = import.meta.env.DEV
  ? AnalyticsNow
  : onDemand("/analytics", () => import("@/pages/analytics/AnalyticsPage").then((m) => m.AnalyticsPage));
export const CareerPage: Page = import.meta.env.DEV
  ? CareerNow
  : onDemand("/career", () => import("@/pages/career/CareerPage").then((m) => m.CareerPage));
export const SettingsPage: Page = import.meta.env.DEV
  ? SettingsNow
  : onDemand("/settings", () => import("@/pages/settings/SettingsPage").then((m) => m.SettingsPage));
export const SocialPage: Page = import.meta.env.DEV
  ? SocialNow
  : onDemand("/social", () => import("@/pages/social/SocialPage").then((m) => m.SocialPage));
export const FriendsInboxPage: Page = import.meta.env.DEV
  ? FriendsInboxNow
  : onDemand("/inbox", () => import("@/pages/social/inbox/FriendsInboxPage").then((m) => m.FriendsInboxPage));

export const AppLayout = lazyWithPreload(() => import("./AppLayout").then((m) => m.AppLayout));

export const DASHBOARD_CODE = [
  AppLayout,
  { preload: () => Promise.all(loaders.filter(({ path }) => path === "/").map(({ load }) => load())) },
];

if (!import.meta.env.DEV && hasSessionToken()) {
  void AppLayout.preload().catch(() => undefined);
  const opened = loaders.find(({ path }) => matchPath(path, window.location.pathname));
  void opened?.load().catch(() => undefined);
}

const pageData = () => import("./pageData");

export function prefetchPage(client: QueryClient, userId: string, pathname: string): void {
  void loaders.find(({ path }) => matchPath(path, pathname))?.load().catch(() => undefined);
  void pageData()
    .then(({ prefetchPageData }) => prefetchPageData(client, userId, pathname))
    .catch(() => undefined);
}

type FetchAhead = "prefetchLatestRounds" | "prefetchLastPlayedCourses";

function fetchAhead(client: QueryClient, userId: string, what: FetchAhead): void {
  void pageData()
    .then((data) => data[what](client, userId))
    .catch(() => undefined);
}

const PREFETCHED_WHEN_IDLE = ["/", "/rounds", "/analytics", "/courses", "/career", "/settings"];

let preloadedFor: string | null = null;

function preloadAll(client: QueryClient, userId: string) {
  preloadedFor = userId;
  keepAppShell();
  for (const { load } of loaders) void load().catch(() => undefined);
  prefetchPages(client, userId);
}

function prefetchPages(client: QueryClient, userId: string) {
  for (const path of PREFETCHED_WHEN_IDLE) prefetchPage(client, userId, path);
}

function outdatedFigures(client: QueryClient, userId: string): number | undefined {
  const dashboard = client.getQueryState(queryKeys.dashboard(userId));
  return dashboard?.isInvalidated ? dashboard.dataUpdatedAt : undefined;
}

const SETTLE_MS = 1000;

function whenIdle(run: () => void): () => void {
  if (typeof window.requestIdleCallback !== "function") {
    const id = window.setTimeout(run, 0);
    return () => window.clearTimeout(id);
  }
  const id = window.requestIdleCallback(run, { timeout: 3000 });
  return () => window.cancelIdleCallback(id);
}

const AHEAD_FROM: Partial<Record<string, FetchAhead>> = {
  "/": "prefetchLatestRounds",
  "/rounds": "prefetchLatestRounds",
  "/courses": "prefetchLastPlayedCourses",
};

function linkedPath(target: EventTarget | null): string | null {
  const link = target instanceof Element ? target.closest("a[href]") : null;
  if (!(link instanceof HTMLAnchorElement) || link.origin !== window.location.origin) return null;
  return link.pathname;
}

const INTENT_EVENTS = ["pointerover", "pointerdown", "focusin"] as const;

export function PrefetchSignedInPages(): null {
  const { userId } = useAuth();
  const { pathname, key: visit } = useLocation();
  const fetchedAheadOn = useRef<string | null>(null);
  const replacedFigures = useRef<number | undefined>(undefined);
  const client = useQueryClient();
  const fetching = useIsFetching();
  const lastUserId = useRef(userId);

  useEffect(() => {
    if (lastUserId.current && lastUserId.current !== userId) {
      forgetOtherGolfers(client, userId);
      preloadedFor = null;
    }
    lastUserId.current = userId;
  }, [client, userId]);

  useEffect(() => {
    if (userId) prefetchPage(client, userId, pathname);
  }, [client, userId, pathname]);

  useEffect(() => {
    if (!userId) return;
    const onIntent = (event: Event) => {
      const path = linkedPath(event.target);
      if (path) prefetchPage(client, userId, path);
    };
    for (const type of INTENT_EVENTS) document.addEventListener(type, onIntent, { passive: true });
    return () => {
      for (const type of INTENT_EVENTS) document.removeEventListener(type, onIntent);
    };
  }, [client, userId]);

  useEffect(() => {
    if (!userId || fetching > 0) return;
    const preload = preloadedFor !== userId;
    const ahead = fetchedAheadOn.current === visit ? undefined : AHEAD_FROM[pathname];
    const roundsLoaded = client.getQueryData(queryKeys.rounds(userId)) !== undefined;
    const outdated = outdatedFigures(client, userId);
    const refresh = outdated !== undefined && outdated !== replacedFigures.current;
    if (!preload && !refresh && !(ahead && roundsLoaded)) return;
    let cancelIdle = () => {};
    const settle = window.setTimeout(() => {
      cancelIdle = whenIdle(() => {
        if (ahead && roundsLoaded) {
          fetchedAheadOn.current = visit;
          fetchAhead(client, userId, ahead);
        }
        replacedFigures.current = outdated;
        if (preload) preloadAll(client, userId);
        else if (refresh) prefetchPages(client, userId);
      });
    }, SETTLE_MS);
    return () => {
      window.clearTimeout(settle);
      cancelIdle();
    };
  }, [client, userId, pathname, visit, fetching]);

  return null;
}
