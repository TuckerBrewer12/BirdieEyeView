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
  { tab: "Putting", milestone: "Break 30 putts", file: "putting" },
  { tab: "GIR", milestone: "9/18 GIR", file: "gir" },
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

test.describe("desktop milestones", { tag: "@desktop" }, () => {
  for (const { tab, milestone, file } of PHONE_TABS) {
    test(`${tab} milestones beside the records, light and dark`, async ({ career }) => {
      await career.open();
      await career.tapMilestoneTab(tab);
      await career.seesMilestone("Milestones", milestone, true);
      await career.capture(`career-milestones-${file}.png`);
      await career.switchToDark();
      await career.capture(`career-milestones-${file}-dark.png`);
    });
  }
});
