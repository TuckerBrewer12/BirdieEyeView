import {
  BREAK_80_ROUND_ID,
  LOWEST_NINE_ROUND_ID,
  LOWEST_ROUND_ID,
  NINE_BREAK_38_ROUND_ID,
  test,
} from "./CareerPage.robot";

test("career asks for every round, the same request as Analytics' All", async ({ career }) => {
  await career.open();
  await career.askedFor({ limit: 500, timeframe: "all", courseId: "all" });
});

test("the last 365 days shows the year's totals and records, and Lifetime brings the career back", async ({
  career,
}) => {
  await career.open();
  await career.seesWindowPicked("Lifetime");
  await career.seesTotal("Pars", "183");

  await career.pickWindow("Last 365 days");

  await career.seesWindowPicked("Last 365 days");
  await career.seesTotalsTitle("Year totals");
  await career.seesMilestoneNote("Career milestones", "7 new personal records in the last 365 days.");
  await career.seesNoMilestone("Career milestones", "Hole-in-One");

  await career.pickWindow("Lifetime");

  await career.seesTotalsTitle("Career totals");
  await career.seesTotal("Pars", "183");
  await career.seesMilestone("Career milestones", "Hole-in-One", false);
});

test("the totals card counts each score with its share, then rounds, GIR, 3-putts and hole-in-ones", async ({
  career,
}) => {
  await career.open();
  await career.seesHolesBesideTitle("432 holes");
  await career.seesScoreMixNote(null);
  await career.seesTotal("Birdies", "23");
  await career.seesShare("Birdies", "5%");
  await career.seesShare("Pars", "42%");
  await career.seesTotal("Triples", "4");
  await career.seesShare("Triples", "1%");
  await career.seesTotal("Rounds", "24");
  await career.seesTotal("GIR", "143");
  await career.seesTotal("3-putts", "57");
  await career.seesTotal("Hole-in-ones", "0");
});

test("a year on, the last 365 days counts the year's rounds and says the score mix stays lifetime", async ({
  career,
}) => {
  await career.openLater();
  await career.pickWindow("Last 365 days");

  await career.seesTotal("Rounds", "16");
  await career.seesTotal("GIR", "108");
  await career.seesTotal("3-putts", "38");
  await career.seesScoreMixNote("Score mix is lifetime, across 432 holes");
  await career.seesTotal("Pars", "183");

  await career.pickWindow("Lifetime");

  await career.seesTotal("Rounds", "24");
  await career.seesScoreMixNote(null);
  await career.seesHolesBesideTitle("432 holes");
});

test("a record opens the round it was set in", async ({ career }) => {
  await career.open();
  await career.seesRecord("Lowest round", "75");

  await career.openRecord("Lowest round");

  await career.isAtRound(LOWEST_ROUND_ID);
});

test("a milestone opens the round it was first reached in", async ({ career }) => {
  await career.open();

  await career.openMilestone("Career milestones", "Break 80");

  await career.isAtRound(BREAK_80_ROUND_ID);
});

test("a year on, a putting milestone first reached before the last year drops out of it", async ({ career }) => {
  await career.openLater();
  await career.seesMilestone("Putting milestones", "Break 30 putts", true);

  await career.pickWindow("Last 365 days");

  await career.seesMilestone("Putting milestones", "Break 30 putts", false);
  await career.seesMilestone("GIR milestones", "9/18 GIR", true);
});

test("the 9-hole records and milestones follow the window", async ({ career }) => {
  await career.openLater();
  await career.seesRecord("Lowest nine", "36", "9-hole records");
  await career.seesMilestone("9-hole milestones", "Break 40", true);
  await career.seesMilestone("9-hole milestones", "Nine under par", false);
  await career.seesMilestone("9-hole putting milestones", "Break 14 putts", true);

  await career.pickWindow("Last 365 days");

  await career.seesMilestoneNote("9-hole milestones", "1 new personal record in the last 365 days.");
  await career.seesMilestone("9-hole milestones", "Break 38", true);
  await career.seesNoMilestone("9-hole milestones", "Break 40");
  await career.seesMilestone("9-hole putting milestones", "Break 14 putts", false);
  await career.seesMilestone("9-hole GIR milestones", "5/9 GIR", true);
  await career.seesRecord("Fewest putts", "14", "9-hole records");
});

test("a 9-hole record opens the round its nine was played in", async ({ career }) => {
  await career.open();

  await career.openRecord("Lowest nine", "9-hole records");

  await career.isAtRound(LOWEST_NINE_ROUND_ID);
});

test("a 9-hole milestone opens the round its nine was first reached in", async ({ career }) => {
  await career.open();

  await career.openMilestone("9-hole milestones", "Break 38");

  await career.isAtRound(NINE_BREAK_38_ROUND_ID);
});

test("the handicap trend follows the window: every round, then only the last year's", async ({ career }) => {
  await career.openLater();
  await career.seesTrendRounds("24 rounds");

  await career.pickWindow("Last 365 days");
  await career.seesTrendRounds("16 rounds");

  await career.pickWindow("Lifetime");
  await career.seesTrendRounds("24 rounds");
});

test("each score count carries its colour", async ({ career }) => {
  await career.open();
  await career.seesTotalInColour("Birdies", "birdie");
  await career.seesTotalInColour("Bogeys", "bogey");
  await career.seesTotalInColour("Doubles", "double");
});

test("with no rounds, Scan a scorecard opens Scan", async ({ career }) => {
  await career.openWithoutRounds();
  await career.seesNoRoundsYet();

  await career.tapScanScorecard();

  await career.isAtScan();
});

test("a failed load offers a retry that brings the career in", async ({ career }) => {
  await career.openFailed();
  await career.seesLoadError();

  career.nextLoadSucceeds();
  await career.retry();

  await career.seesCareer();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("the milestone tabs show one list at a time, and re-tapping the open one keeps it", async ({ career }) => {
    await career.open();
    await career.seesMilestone("Milestones", "Break 80", true);

    await career.tapMilestoneTab("Putting");
    await career.seesMilestone("Milestones", "Break 30 putts", true);
    await career.seesNoMilestone("Milestones", "Break 80");

    await career.tapMilestoneTab("Putting");
    await career.seesMilestone("Milestones", "Break 30 putts", true);

    await career.tapMilestoneTab("GIR");
    await career.seesMilestone("Milestones", "9/18 GIR", true);
    await career.seesNoMilestone("Milestones", "Break 30 putts");
  });

  test("the 9-hole milestone tabs switch their own list and leave the 18-hole one alone", async ({ career }) => {
    await career.open();
    await career.seesMilestone("9-hole milestones", "Break 38", true);

    await career.tapMilestoneTab("GIR", "9-hole milestones");

    await career.seesMilestone("9-hole milestones", "5/9 GIR", true);
    await career.seesNoMilestone("9-hole milestones", "Break 38");
    await career.seesMilestone("Milestones", "Break 80", true);
  });
});
