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

  await career.pickWindow("Last 365 Days");

  await career.seesWindowPicked("Last 365 Days");
  await career.seesTotalsTitle("Year Totals");
  await career.seesTotal("Triples", "4");
  await career.seesNoTotal("Pars");
  await career.seesMilestoneNote("Career Milestones", "7 new personal records in the last 365 days.");
  await career.seesNoMilestone("Career Milestones", "Hole-in-One");

  await career.pickWindow("Lifetime");

  await career.seesTotalsTitle("Career Totals");
  await career.seesTotal("Pars", "183");
  await career.seesMilestone("Career Milestones", "Hole-in-One", false);
});

test("a record opens the round it was set in", async ({ career }) => {
  await career.open();
  await career.seesRecord("Lowest Round", "75");

  await career.openRecord("Lowest Round");

  await career.isAtRound(LOWEST_ROUND_ID);
});

test("a milestone opens the round it was first reached in", async ({ career }) => {
  await career.open();

  await career.openMilestone("Career Milestones", "Break 80");

  await career.isAtRound(BREAK_80_ROUND_ID);
});

test("a year on, a putting milestone first reached before the last year drops out of it", async ({ career }) => {
  await career.openLater();
  await career.seesMilestone("Putting Milestones", "Break 30 Putts", true);

  await career.pickWindow("Last 365 Days");

  await career.seesMilestone("Putting Milestones", "Break 30 Putts", false);
  await career.seesMilestone("GIR Milestones", "9/18 GIR", true);
});

test("the 9-hole records and milestones sit under the 18-hole ones and follow the window", async ({ career }) => {
  await career.openLater();
  await career.seesNineHoleCardsUnderTheEighteenHoleOnes();
  await career.seesRecord("Lowest Nine", "36", "9-Hole Records");
  await career.seesMilestone("9-Hole Milestones", "Break 40", true);
  await career.seesMilestone("9-Hole Milestones", "Nine Under Par", false);
  await career.seesMilestone("9-Hole Putting Milestones", "Break 14 Putts", true);

  await career.pickWindow("Last 365 Days");

  await career.seesMilestoneNote("9-Hole Milestones", "1 new personal record in the last 365 days.");
  await career.seesMilestone("9-Hole Milestones", "Break 38", true);
  await career.seesNoMilestone("9-Hole Milestones", "Break 40");
  await career.seesMilestone("9-Hole Putting Milestones", "Break 14 Putts", false);
  await career.seesMilestone("9-Hole GIR Milestones", "5/9 GIR", true);
  await career.seesRecord("Fewest Putts", "14", "9-Hole Records");
});

test("a 9-hole record opens the round its nine was played in", async ({ career }) => {
  await career.open();

  await career.openRecord("Lowest Nine", "9-Hole Records");

  await career.isAtRound(LOWEST_NINE_ROUND_ID);
});

test("a 9-hole milestone opens the round its nine was first reached in", async ({ career }) => {
  await career.open();

  await career.openMilestone("9-Hole Milestones", "Break 38");

  await career.isAtRound(NINE_BREAK_38_ROUND_ID);
});

test("the handicap trend follows the window: every round, then only the last year's", async ({ career }) => {
  await career.openLater();
  await career.seesTrendRounds("24 rounds");

  await career.pickWindow("Last 365 Days");
  await career.seesTrendRounds("16 rounds");

  await career.pickWindow("Lifetime");
  await career.seesTrendRounds("24 rounds");
});

test("each score total is named in its colour", async ({ career }) => {
  await career.open();
  await career.seesTotalInColour("Birdies", "birdie");
  await career.seesTotalInColour("Bogeys", "bogey");
  await career.seesTotalInColour("Hole-in-Ones", "eagle");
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
    await career.seesMilestone("Milestones", "Break 30 Putts", true);
    await career.seesNoMilestone("Milestones", "Break 80");

    await career.tapMilestoneTab("Putting");
    await career.seesMilestone("Milestones", "Break 30 Putts", true);

    await career.tapMilestoneTab("GIR");
    await career.seesMilestone("Milestones", "9/18 GIR", true);
    await career.seesNoMilestone("Milestones", "Break 30 Putts");
  });

  test("the 9-hole milestone tabs switch their own list and leave the 18-hole one alone", async ({ career }) => {
    await career.open();
    await career.seesMilestone("9-Hole Milestones", "Break 38", true);

    await career.tapMilestoneTab("GIR", "9-Hole Milestones");

    await career.seesMilestone("9-Hole Milestones", "5/9 GIR", true);
    await career.seesNoMilestone("9-Hole Milestones", "Break 38");
    await career.seesMilestone("Milestones", "Break 80", true);
  });
});
