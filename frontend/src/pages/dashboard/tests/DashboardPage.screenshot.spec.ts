import { test } from "./DashboardPage.robot";

test("populated dashboard, light and dark", async ({ dashboard }) => {
  await dashboard.open();
  await dashboard.seesLastRound("Half Moon Bay", "78");
  await dashboard.capture("dashboard-populated.png");
  await dashboard.switchToDark();
  await dashboard.capture("dashboard-populated-dark.png");
});

test("handicap sheet open, light and dark", async ({ dashboard }) => {
  await dashboard.open();
  await dashboard.openHandicapSheet();
  await dashboard.seesHandicapSheet();
  await dashboard.capture("dashboard-handicap-sheet.png", { fullPage: false });
  await dashboard.switchToDark();
  await dashboard.capture("dashboard-handicap-sheet-dark.png", { fullPage: false });
});

test("handicap sheet with unrated rounds, light and dark", async ({ dashboard }) => {
  await dashboard.openWithUnratedRounds();
  await dashboard.openHandicapSheet();
  await dashboard.seesUnratedNote();
  await dashboard.capture("dashboard-handicap-sheet-unrated.png", { fullPage: false });
  await dashboard.switchToDark();
  await dashboard.capture("dashboard-handicap-sheet-unrated-dark.png", { fullPage: false });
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

test("handicap sheet with no completed differentials", async ({ dashboard }) => {
  await dashboard.openWithoutDifferentials();
  await dashboard.seesHandicapSheet();
  await dashboard.capture("dashboard-handicap-no-differentials.png", { fullPage: false });
});

test("load failed", async ({ dashboard }) => {
  await dashboard.openFailed();
  await dashboard.seesLoadError();
  await dashboard.capture("dashboard-load-failed.png");
});

test.describe("a narrow desktop window", { tag: "@desktop" }, () => {
  test.use({ viewport: { width: 1100, height: 800 } });

  test("score mix legend stacks inside its card", async ({ dashboard }) => {
    await dashboard.open();
    await dashboard.seesScoreMixLegendInsideItsCard();
    await dashboard.capture("dashboard-narrow-desktop.png", { fullPage: false });
  });
});

test.describe("a tablet-width window", { tag: "@desktop" }, () => {
  test.use({ viewport: { width: 900, height: 800 } });

  test("score mix legend sits under its donut", async ({ dashboard }) => {
    await dashboard.open();
    await dashboard.seesScoreMixLegendInsideItsCard();
    await dashboard.capture("dashboard-tablet-width.png", { fullPage: false });
  });
});
