import { test } from "./LandingPage.robot";

test("landing page, light and dark", async ({ landing }) => {
  await landing.open();
  await landing.seesHeadline("Scan your scorecard.");
  await landing.capture("landing.png");
  await landing.switchToDark();
  await landing.capture("landing-dark.png");
});

test("the page before the app's code arrives looks the same", async ({ landing }) => {
  await landing.openWithoutAppCode();
  await landing.seesHeroPhoto();
  await landing.capture("landing.png");
});

test("a chosen card, ready to scan", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.seesChosenCard();
  await landing.capture("landing-card-chosen.png");
});

test("a scanned card, with the way to keep it", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.capture("landing-scanned.png");
});

test("a failed scan, with the way to report it", async ({ landing }) => {
  await landing.open({ scanFails: true, reportStorage: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScanFailed();
  await landing.seesReportOffered();
  await landing.capture("landing-scan-failed.png");
});
