import { test } from "./RoundDetailPage.robot";
import { searchableCourses } from "../../../../testing/fixtures/courses";
import {
  pebbleBeachCourse,
  roundComparison,
  scannedRound,
  shotHalfMoonBayCourse as halfMoonBayCourse,
  shotHalfMoonBayRound as halfMoonBayRound,
  shotRatedHalfMoonBayCourse as ratedHalfMoonBayCourse,
  shotRatedHalfMoonBayRound as ratedHalfMoonBayRound,
} from "../../../../testing/fixtures/roundDetails";

test("populated round, light and dark", async ({ roundDetail }) => {
  await roundDetail.open(ratedHalfMoonBayRound, {
    fullCourses: [ratedHalfMoonBayCourse],
    handicapEffects: { [ratedHalfMoonBayRound.id ?? ""]: { index_after: 12.4, index_change: -0.3 } },
  });
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.seesHandicapAfter("12.4");
  await roundDetail.capture("round-detail-populated.png");
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-populated-dark.png");
});

const LONG_NAME = "The Links at Spanish Bay at Pebble Beach Resort";
const longNameCourse = { ...ratedHalfMoonBayCourse, name: LONG_NAME };
const longNameRound = { ...ratedHalfMoonBayRound, course: longNameCourse };

test("a long course name beside the updated handicap, light and dark", async ({ roundDetail }) => {
  await roundDetail.open(longNameRound, {
    fullCourses: [longNameCourse],
    handicapEffects: { [longNameRound.id ?? ""]: { index_after: 12.4, index_change: -0.3 } },
  });
  await roundDetail.seesCourse(LONG_NAME);
  await roundDetail.seesHandicapAfter("12.4");
  await roundDetail.capture("round-detail-long-name.png", { fullPage: false });
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-long-name-dark.png", { fullPage: false });
});

test("unlinked round", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound);
  await roundDetail.seesCourse("Scanned Scorecard");
  await roundDetail.capture("round-detail-unlinked.png");
});

test("load failed", async ({ roundDetail }) => {
  await roundDetail.openFailing(halfMoonBayRound, { roundError: "Could not load this round." });
  await roundDetail.seesLoadError("Could not load this round.");
  await roundDetail.capture("round-detail-load-error.png");
});

test("round not found", async ({ roundDetail }) => {
  await roundDetail.openFailing(halfMoonBayRound, {}, "/rounds/missing");
  await roundDetail.seesLoadError("We couldn't find this round.");
  await roundDetail.seesNoRetry();
  await roundDetail.capture("round-detail-not-found.png");
});

test("course link panel open", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound, { courses: searchableCourses, fullCourses: [pebbleBeachCourse] });
  await roundDetail.tapLinkCourse();
  await roundDetail.seesLinkPanel();
  await roundDetail.capture("round-detail-link-open.png");
});

test("course link failed", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound, {
    courses: searchableCourses,
    fullCourses: [pebbleBeachCourse],
    linkError: "That course is not available.",
  });
  await roundDetail.tapLinkCourse();
  await roundDetail.searchCourses("Pebble");
  await roundDetail.pickCourse("Pebble Beach");
  await roundDetail.seesLinkError("That course is not available.");
  await roundDetail.capture("round-detail-link-error.png");
});

test("delete confirmation", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapDelete();
  await roundDetail.seesDeleteConfirm();
  await roundDetail.capture("round-detail-delete-confirm.png", { fullPage: false });
});

test("vs your average, light and dark", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, {
    fullCourses: [halfMoonBayCourse],
    comparison: roundComparison,
  });
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.seesComparison(
    "Last 20",
    { title: "vs your average", average: "80.4", gap: "2.4" },
    { label: "Putts", average: "33.1", difference: "\u22121.1" },
  );
  await roundDetail.capture("round-detail-comparison.png");
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-comparison-dark.png");
});

test("edit mode, light and dark", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.seesEditing();
  await roundDetail.capture("round-detail-edit.png");
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-edit-dark.png");
});

test.describe("a narrow desktop window", () => {
  test.use({ viewport: { width: 820, height: 1400 } });

  test("score pills keep a gap in view and edit mode, light and dark", async ({ roundDetail }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop", "one narrow width is enough");
    await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
    await roundDetail.seesCourse("Half Moon Bay");
    await roundDetail.capture("round-detail-narrow.png");
    await roundDetail.tapEdit();
    await roundDetail.seesEditing();
    await roundDetail.capture("round-detail-narrow-edit.png");
    await roundDetail.switchToDark();
    await roundDetail.capture("round-detail-narrow-edit-dark.png");
  });
});

test("leaving mid-edit", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.changeStrokes(1, 7);
  await roundDetail.leaveTo("Analytics");
  await roundDetail.seesLeavePrompt();
  await roundDetail.capture("round-detail-unsaved-prompt.png");
});

test("edit mode on a course with no tees", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound);
  await roundDetail.tapEdit();
  await roundDetail.seesTeeField();
  await roundDetail.capture("round-detail-edit-no-tees.png");
});

test("hole picker on a phone, light and dark", { tag: "@phone" }, async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.tapHole("Hole 5, par 4, score 6");
  await roundDetail.seesHolePicker(5, "Par 4 · Hcp 5");
  await roundDetail.capture("round-detail-hole-picker.png", { fullPage: false });
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-hole-picker-dark.png", { fullPage: false });
});
