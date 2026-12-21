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
  await career.pickWindow("Last 365 Days");
  await career.seesTotalsTitle("Year Totals");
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
  { tab: "Putting", milestone: "Break 30 Putts", file: "putting" },
  { tab: "GIR", milestone: "9/18 GIR", file: "gir" },
] as const;

const NINE_HOLE_PHONE_TABS = [
  { tab: "Putting", milestone: "Break 14 Putts", file: "putting" },
  { tab: "GIR", milestone: "5/9 GIR", file: "gir" },
] as const;

test.describe("phone milestones", { tag: "@phone" }, () => {
  for (const { tab, milestone, file } of PHONE_TABS) {
    test(`${tab} milestones, light and dark`, async ({ career }) => {
      await career.open();
      await career.tapMilestoneTab(tab);
      await career.seesMilestone("Milestones", milestone, true);
      await career.capture(`career-milestones-${file}.png`);
      await career.switchToDark();
      await career.capture(`career-milestones-${file}-dark.png`);
    });
  }
});

test.describe("phone 9-hole milestones", { tag: "@phone" }, () => {
  for (const { tab, milestone, file } of NINE_HOLE_PHONE_TABS) {
    test(`9-hole ${tab} milestones, light and dark`, async ({ career }) => {
      await career.open();
      await career.tapMilestoneTab(tab, "9-Hole Milestones");
      await career.seesMilestone("9-Hole Milestones", milestone, true);
      await career.capture(`career-nine-hole-milestones-${file}.png`);
      await career.switchToDark();
      await career.capture(`career-nine-hole-milestones-${file}-dark.png`);
    });
  }
});
