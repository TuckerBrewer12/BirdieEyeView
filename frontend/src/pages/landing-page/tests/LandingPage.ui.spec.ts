import { test } from "./LandingPage.robot";
import { UNREAD_CARDS, unreadCardMessage } from "../../../testing/fakes/scanResponses";
import { BACK_NINE_SCORE, NINE_SCORE, SECOND_PLAYER_SCORE, backNineCard, nineCard } from "../../../testing/fixtures/scan";

test("the scanner is on screen without scrolling", async ({ landing }) => {
  await landing.open();
  await landing.seesScanner();
});

test("the hero's photo gives way to the card's setup, then to the scanned round", async ({ landing }) => {
  await landing.open();
  await landing.seesHeroPhoto();
  await landing.chooseScorecard();
  await landing.seesChosenCard();
  await landing.seesHeroPhoto(false);
  await landing.tapScan();
  await landing.seesScannedCard();
});

test("a card scanned as 9 holes tells the scan so and shows one nine", async ({ landing }) => {
  await landing.open({ scan: nineCard });
  await landing.chooseScorecard();
  await landing.chooseHoles(9);
  await landing.tapScan();
  await landing.seesScanToldNineHoles();
  await landing.seesScannedCard();
  await landing.seesOneNine();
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

test("the chosen player's nine waits through sign in and saves as a front nine", async ({ landing }) => {
  await landing.open({ severalPlayers: true });
  await landing.chooseScorecard();
  await landing.chooseHoles(9);
  await landing.tapScan();
  await landing.selectPlayer(2);
  await landing.confirmPlayer(2);
  await landing.seesScannedCard();
  await landing.tapSignIn();
  await landing.signIn();
  await landing.seesScanWaitingToSave();
  await landing.seesNinePlayed("Front nine");
  await landing.tapSaveRound();
  await landing.seesRoundSaved();
  await landing.seesNineSaved("front", SECOND_PLAYER_SCORE);
  await landing.seesNoKeptScan();
});

test("a back nine waits through sign in and saves as a back nine", async ({ landing }) => {
  await landing.open({ scan: backNineCard });
  await landing.chooseScorecard();
  await landing.chooseHoles(9);
  await landing.tapScan();
  await landing.seesScannedCard();
  await landing.tapSignIn();
  await landing.signIn();
  await landing.seesScanWaitingToSave();
  await landing.seesNinePlayed("Back nine");
  await landing.tapSaveRound();
  await landing.seesRoundSaved();
  await landing.seesNineSaved("back", BACK_NINE_SCORE);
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

for (const viewport of [{ width: 1280, height: 720 }, { width: 390, height: 844 }, { width: 320, height: 640 }]) {
  test.describe(`at ${viewport.width}px`, () => {
    test.use({ viewport });

    test("a failed scan shows the server's whole message", async ({ landing }) => {
      for (const card of UNREAD_CARDS) {
        await landing.open({ unreadCard: card });
        await landing.chooseScorecard();
        await landing.tapScan();
        await landing.seesWholeFailure(unreadCardMessage(card));
      }
    });
  });
}

test("a failed scan can be reported without an account", async ({ landing }) => {
  await landing.open({ scanFails: true, reportStorage: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesScanFailed();
  await landing.tapReportScan();
  await landing.tapSendReport();
  await landing.seesReportSent();
});

test("a card whose golfer can't be found asks which player you are, with Player 1 selected, and shows it as it is", async ({
  landing,
}) => {
  await landing.open({ severalPlayers: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesPlayerChoice(2);
  await landing.seesPlayerSelected(1);
  await landing.confirmPlayer(1);
  await landing.seesScanSentAs("no putts recorded. I am player 1");
  await landing.seesScannedCard();
  await landing.seesScannedScore(NINE_SCORE);
});

test("switching the choice to Player 2 shows their nine once confirmed", async ({ landing }) => {
  await landing.open({ severalPlayers: true });
  await landing.chooseScorecard();
  await landing.chooseHoles(9);
  await landing.tapScan();
  await landing.seesPlayerChoice(2);
  await landing.selectPlayer(2);
  await landing.seesPlayerSelected(2);
  await landing.seesScansSent(1);
  await landing.confirmPlayer(2);
  await landing.seesScanSentAs("no putts recorded. 9 holes played. I am player 2");
  await landing.seesScannedCard();
  await landing.seesOneNine();
  await landing.seesScannedScore(SECOND_PLAYER_SCORE);
});

test("the player choice goes back to the card", async ({ landing }) => {
  await landing.open({ severalPlayers: true });
  await landing.chooseScorecard();
  await landing.tapScan();
  await landing.seesPlayerChoice(2);
  await landing.tapBackFromPlayers();
  await landing.seesChosenCard();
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
