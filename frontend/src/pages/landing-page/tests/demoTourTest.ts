import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { TOUR_LAYOUTS, TOUR_SCREENS, tourImage, type TourLayout } from "../components/demoTour";

const LAYOUTS = Object.keys(TOUR_LAYOUTS) as TourLayout[];
const IMAGES = TOUR_SCREENS.flatMap((screen) => LAYOUTS.map((layout) => tourImage(screen, layout)));

describe("tourImage", () => {
  it.each(IMAGES)("points at a WebP the site ships: %s", (url) => {
    const file = readFileSync(`public${url}`);
    expect(url).toMatch(/\.webp$/);
    expect(file.toString("latin1", 8, 12)).toBe("WEBP");
  });
});
