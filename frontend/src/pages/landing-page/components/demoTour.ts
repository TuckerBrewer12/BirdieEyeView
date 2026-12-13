export const TOUR_SCREENS = ["dashboard", "handicap", "analytics", "profile"] as const;
export type TourScreen = (typeof TOUR_SCREENS)[number];

export const TOUR_WIDTH = { wide: 1100, narrow: 390 } as const;
