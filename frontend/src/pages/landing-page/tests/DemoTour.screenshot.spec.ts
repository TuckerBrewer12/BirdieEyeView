import { test } from "./DemoTour.robot";

test("the tour's dashboard, light and dark", async ({ tour }) => {
  await tour.open();
  await tour.waitsFor("dashboard");
  await tour.seesDashboard();
  await tour.capture("tour-dashboard.png");
  await tour.switchToDark();
  await tour.capture("tour-dashboard-dark.png");
});

test("the tour's handicap sheet", async ({ tour }) => {
  await tour.open();
  await tour.waitsFor("handicap");
  await tour.seesHandicapSheet();
  await tour.capture("tour-handicap.png");
});

test("the tour's analytics", async ({ tour }) => {
  await tour.open();
  await tour.waitsFor("analytics");
  await tour.seesAnalytics();
  await tour.capture("tour-analytics.png");
});

test("the tour's profile", async ({ tour }) => {
  await tour.open();
  await tour.waitsFor("profile");
  await tour.seesProfile();
  await tour.capture("tour-profile.png");
});
