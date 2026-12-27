import { SIGNED_IN_KEYS } from "../../../lib/sessionToken";
import { test } from "./LandingPage.robot";

test("the scanner is on screen without scrolling", async ({ landing }) => {
  await landing.open();
  await landing.seesScanner();
});

test("a new visitor sees the page before the app's code arrives", async ({ landing }) => {
  await landing.openWithoutAppCode();
  await landing.seesHeadline("Scan your scorecard.");
  await landing.seesScanner();
  await landing.seesHeroPhoto();
});

for (const signedInKey of SIGNED_IN_KEYS) {
  test(`a browser holding ${signedInKey} never sees the landing page first`, async ({ landing }) => {
    await landing.openWithoutAppCode({ signedInKey });
    await landing.seesNothingYet();
  });
}

test("the hero's photo gives way to the card's setup, then to the scanned round", async ({ landing }) => {
  await landing.open();
  await landing.seesHeroPhoto();
  await landing.chooseScorecard();
  await landing.seesChosenCard();
  await landing.seesHeroPhoto(false);
  await landing.tapScan();
  await landing.seesScannedCard();
});

test("Sign up free under the scanned round goes to register", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.tapSignUp("Sign up free");
  await landing.goesTo("/register");
});

test("a scanned round waits through sign in, ready to save", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.tapSignIn();
  await landing.signIn();
  await landing.seesScanWaitingToSave();
  await landing.tapSaveRound();
  await landing.seesRoundSaved();
  await landing.seesNoKeptScan();
});

test("scan another forgets the round it was keeping", async ({ landing }) => {
  await landing.open();
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.tapScanAnother();
  await landing.tapSignUp("Sign up");
  await landing.goesTo("/register");
  await landing.seesNoKeptScan();
});

test("a failed scan keeps the photo and says why", async ({ landing }) => {
  await landing.open({ scanFails: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScanFailed();
});

test("a failed scan can be reported without an account", async ({ landing }) => {
  await landing.open({ scanFails: true, reportStorage: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScanFailed();
  await landing.tapReportScan();
  await landing.tapSendReport();
  await landing.seesReportSent();
});

test("or sign up free, under Try it, goes to register", async ({ landing }) => {
  await landing.open();
  await landing.tapSignUp("sign up free");
  await landing.goesTo("/register");
});

test("the nav's sign up goes to register", async ({ landing }) => {
  await landing.open();
  await landing.tapSignUp();
  await landing.goesTo("/register");
});

test("the theme toggle switches the page, and the choice survives a reload", async ({ landing }) => {
  await landing.open();
  await landing.seesTheme("light");
  await landing.tapThemeToggle();
  await landing.seesTheme("dark");
  await landing.reload();
  await landing.seesTheme("dark");
  await landing.tapThemeToggle();
  await landing.seesTheme("light");
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("scan another is in reach on the scanned card and starts over", async ({ landing }) => {
    await landing.open();
    await landing.chooseScorecard();
    await landing.tapScan();
    await landing.seesScannedCard();
    await landing.tapScanAnother();
    await landing.seesScanner();
  });

  test("the scanner is on screen without scrolling", async ({ landing }) => {
    await landing.open();
    await landing.seesScanner();
  });

  test("or sign up free, under Try it, goes to register", async ({ landing }) => {
    await landing.open();
    await landing.tapSignUp("sign up free");
    await landing.goesTo("/register");
  });
});
