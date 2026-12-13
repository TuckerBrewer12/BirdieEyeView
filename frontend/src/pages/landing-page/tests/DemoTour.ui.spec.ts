import { test } from "./DemoTour.robot";

test("the tour walks the live app: dashboard, handicap, analytics, profile", async ({ tour }) => {
  await tour.open();
  await tour.waitsFor("dashboard");
  await tour.seesDashboard();
  await tour.waitsFor("handicapTap");
  await tour.seesTapOnHandicap();
  await tour.waitsFor("handicap");
  await tour.seesHandicapSheet();
  await tour.waitsFor("analytics");
  await tour.seesAnalytics();
  await tour.waitsFor("profile");
  await tour.seesProfile();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("the tap lands on the handicap and opens its sheet", async ({ tour }) => {
    await tour.open();
    await tour.waitsFor("handicapTap");
    await tour.seesTapOnHandicap();
    await tour.waitsFor("handicap");
    await tour.seesHandicapSheet();
  });

  test("the tour's handicap sheet leaves the page scrollable", async ({ tour }) => {
    await tour.open();
    await tour.waitsFor("handicap");
    await tour.seesHandicapSheet();
    await tour.seesPageStillScrolls();
  });
});
