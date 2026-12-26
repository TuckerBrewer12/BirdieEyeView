import { test } from "./RoundDetailPage.robot";
import { searchableCourses } from "../../../../testing/fixtures/courses";
import {
  halfMoonBayCourse,
  halfMoonBayRound,
  nineHoleRound,
  pebbleBeachCourse,
  ratedHalfMoonBayCourse,
  ratedHalfMoonBayRound,
  roundComparison,
  scannedRound,
} from "../../../../testing/fixtures/roundDetails";

test("populated round, light and dark", async ({ roundDetail }) => {
  await roundDetail.open(ratedHalfMoonBayRound, {
    fullCourses: [ratedHalfMoonBayCourse],
  });
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.capture("round-detail-populated.png");
  await roundDetail.switchToDark();
  await roundDetail.capture("round-detail-populated-dark.png");
});

test("nine-hole round", async ({ roundDetail }) => {
  await roundDetail.open(nineHoleRound);
  await roundDetail.seesCourse("Twilight Nine");
  await roundDetail.capture("round-detail-nine.png");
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

test("vs your average", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, {
    fullCourses: [halfMoonBayCourse],
    comparison: roundComparison,
  });
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.seesComparison("L20", { label: "Score", average: "80.4", difference: "\u22122.4" });
  await roundDetail.capture("round-detail-comparison.png");
});

test("edit mode", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.seesEditing();
  await roundDetail.capture("round-detail-edit.png");
});

test("leaving mid-edit", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(1, 7);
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
