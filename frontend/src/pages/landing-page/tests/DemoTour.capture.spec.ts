import { test } from "./DemoTour.robot";
import { TOUR_LAYOUTS, TOUR_THEMES, tourImageName, type TourLayout } from "../components/demoTour";

for (const layout of Object.keys(TOUR_LAYOUTS) as TourLayout[]) {
  const { width, height, deviceScaleFactor } = TOUR_LAYOUTS[layout];

  for (const theme of TOUR_THEMES) {
    test.describe(`${layout} ${theme} captures`, () => {
      test.use({ viewport: { width, height }, deviceScaleFactor, colorScheme: theme });

      test.beforeEach(async ({ tour }) => {
        await tour.prepare();
      });

      test("dashboard, and the handicap behind it", async ({ tour }) => {
        await tour.openDashboard();
        await tour.seesTheme(theme);
        await tour.capture(tourImageName("dashboard", layout, theme));
        await tour.seesHandicapTap(layout);
        await tour.openHandicap();
        await tour.capture(tourImageName("handicap", layout, theme));
      });

      test("analytics", async ({ tour }) => {
        await tour.openAnalytics();
        await tour.seesTheme(theme);
        await tour.seesAnalytics();
        await tour.capture(tourImageName("analytics", layout, theme));
      });

      test("profile", async ({ tour }) => {
        await tour.openProfile();
        await tour.seesTheme(theme);
        await tour.seesProfile();
        await tour.capture(tourImageName("profile", layout, theme));
      });
    });
  }
}
