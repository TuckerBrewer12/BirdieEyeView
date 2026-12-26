import { test } from "./CareerPage.robot";

test("populated career, light and dark", async ({ career }) => {
  await career.open();
  await career.seesCareer();
  await career.capture("career-populated.png");
  await career.switchToDark();
  await career.capture("career-populated-dark.png");
});

test("the last year's records", async ({ career }) => {
  await career.openLater();
  await career.pickWindow("Last 365 days");
  await career.seesTotalsTitle("Year totals");
  await career.capture("career-last-year.png");
});

test("no rounds yet", async ({ career }) => {
  await career.openWithoutRounds();
  await career.seesNoRoundsYet();
  await career.capture("career-no-rounds.png");
});

test("load failed", async ({ career }) => {
  await career.openFailed();
  await career.seesLoadError();
  await career.capture("career-load-failed.png");
});

const PHONE_TABS = [
  { card: "Milestones", tab: "Putting", milestone: "Break 30 putts", file: "putting" },
  { card: "Milestones", tab: "GIR", milestone: "9/18 GIR", file: "gir" },
  { card: "9-hole milestones", tab: "Putting", milestone: "Break 14 putts", file: "nine-hole-putting" },
  { card: "9-hole milestones", tab: "GIR", milestone: "5/9 GIR", file: "nine-hole-gir" },
] as const;

test.describe("phone milestones", { tag: "@phone" }, () => {
  for (const { card, tab, milestone, file } of PHONE_TABS) {
    test(`${card}: ${tab}, light and dark`, async ({ career }) => {
      await career.open();
      await career.tapMilestoneTab(tab, card);
      await career.seesMilestone(card, milestone, true);
      await career.capture(`career-milestones-${file}.png`);
      await career.switchToDark();
      await career.capture(`career-milestones-${file}-dark.png`);
    });
  }
});
