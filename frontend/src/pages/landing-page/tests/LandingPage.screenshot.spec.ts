import { test } from "./LandingPage.robot";
import { UNREAD_HOLE, unreadCardMessage } from "../../../testing/fakes/scanResponses";
import { nineCard } from "../../../testing/fixtures/scan";

test("landing page, light and dark", async ({ landing }) => {
  await landing.open();
  await landing.seesHeadline("Scan your scorecard.");
  await landing.capture("landing.png");
  await landing.switchToDark();
  await landing.capture("landing-dark.png");
});

test("a chosen card, ready to scan", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.seesChosenCard();
  await landing.capture("landing-card-chosen.png");
});

test("a failed scan that names the hole it couldn't read", async ({ landing }) => {
  await landing.open({ unreadCard: UNREAD_HOLE });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesWholeFailure(unreadCardMessage(UNREAD_HOLE));
  await landing.capture("landing-scan-failed-hole.png");
});

test("choosing which player you are", async ({ landing }) => {
  await landing.open({ severalPlayers: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesPlayerChoice(2);
  await landing.seesPlayerSelected(1);
  await landing.capture("landing-choose-player.png");
});

test("a scanned card, with the way to keep it", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.capture("landing-scanned.png");
});

test("a card scanned as 9 holes", async ({ landing }) => {
  await landing.open({ scan: nineCard });
  await landing.chooseScorecard();
  await landing.chooseHoles(9);
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.seesOneNine();
  await landing.capture("landing-scanned-nine.png");
});

test("a failed scan, with the way to report it", async ({ landing }) => {
  await landing.open({ scanFails: true, reportStorage: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScanFailed();
  await landing.seesReportOffered();
  await landing.capture("landing-scan-failed.png");
});
