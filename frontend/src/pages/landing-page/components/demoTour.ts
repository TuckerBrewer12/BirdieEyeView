import { fromBreakpoint } from "@/brand/theme";
import type { ResolvedTheme } from "@/domain/theme";

export const TOUR_SCREENS = ["dashboard", "handicap", "analytics", "profile"] as const;
export type TourScreen = (typeof TOUR_SCREENS)[number];

export const TOUR_LAYOUTS = {
  wide: { width: 1100, height: 1100, deviceScaleFactor: 1 },
  narrow: { width: 390, height: 520, deviceScaleFactor: 2 },
} as const;
export type TourLayout = keyof typeof TOUR_LAYOUTS;

export const WIDE_FRAME_MEDIA = fromBreakpoint("sm");

export const TOUR_THEMES = ["light", "dark"] as const satisfies readonly ResolvedTheme[];

export function tourImageName(screen: TourScreen, layout: TourLayout, theme: ResolvedTheme): string {
  return theme === "dark" ? `${screen}-${layout}-dark.png` : `${screen}-${layout}.png`;
}

export function tourImage(screen: TourScreen, layout: TourLayout, theme: ResolvedTheme): string {
  return `/demo-tour/${tourImageName(screen, layout, theme)}`;
}

export const HANDICAP_TAP: Record<TourLayout, { x: number; y: number }> = {
  wide: { x: 0.3, y: 0.094 },
  narrow: { x: 0.774, y: 0.192 },
};
