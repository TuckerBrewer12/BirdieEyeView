import { test } from "./DashboardPage.robot";

test("populated dashboard, light and dark", async ({ dashboard }) => {
  await dashboard.open();
  await dashboard.seesLastRound("Half Moon Bay", "78");
  await dashboard.capture("dashboard-populated.png");
  await dashboard.switchToDark();
  await dashboard.capture("dashboard-populated-dark.png");
});

test("handicap sheet open", async ({ dashboard }) => {
  await dashboard.open();
  await dashboard.openHandicapSheet();
  await dashboard.seesHandicapSheet();
  await dashboard.capture("dashboard-handicap-sheet.png", { fullPage: false });
});

test("a new golfer with no rounds", async ({ dashboard }) => {
  await dashboard.openAsNewGolfer();
  await dashboard.seesFirstRoundOffer();
  await dashboard.capture("dashboard-no-rounds.png");
});

test("handicap sheet with nines counted against an expected nine", async ({ dashboard }) => {
  await dashboard.openNineBreakdown();
  await dashboard.seesHandicapSheet();
  await dashboard.seesNineDetails();
  await dashboard.capture("dashboard-handicap-nines.png", { fullPage: false });
});

test("handicap sheet with rounds that have no course rating", async ({ dashboard }) => {
  await dashboard.openWithUnratedRounds();
  await dashboard.seesUnratedRoundsNote();
  await dashboard.capture("dashboard-handicap-unrated.png", { fullPage: false });
});

test("handicap sheet with no completed differentials", async ({ dashboard }) => {
  await dashboard.openWithoutDifferentials();
  await dashboard.seesHandicapSheet();
  await dashboard.capture("dashboard-handicap-no-differentials.png", { fullPage: false });
});
