import { BACK_SIDE, FRONT_SIDE, test } from "./ScanPage.robot";
import { pebbleBeachCourse } from "../../../testing/fixtures/roundDetails";
import {
  SCANNED_COURSE_NAME,
  backNineCard,
  nineCard,
  nineOfEighteenCard,
  scannedCard,
  scannedTeeCard,
  twoGolfersNine,
  UNSURE_HOLES,
  unsureCard,
  unsureNineCard,
} from "../../../testing/fixtures/scan";
import { SECOND_PHOTO_UNREAD, TWO_FRONTS, UNREAD_HOLE, unreadCardMessage } from "../../../testing/fakes/scanResponses";

test("upload, nothing picked, light and dark", async ({ scan }) => {
  await scan.open();
  await scan.seesUpload();
  await scan.capture("scan-upload.png");
  await scan.switchToDark();
  await scan.capture("scan-upload-dark.png");
});

test("a chosen card, ready to scan", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.seesChosenCard();
  await scan.capture("scan-card-chosen.png");
});

test("both sides of a card, ready to scan, light and dark", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.seesEighteenFromTwoPhotos();
  await scan.capture("scan-two-photos.png");
  await scan.switchToDark();
  await scan.capture("scan-two-photos-dark.png");
});

test("a course picked ahead of the scan", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesPresetCourse("Pebble Beach");
  await scan.capture("scan-course-picked.png");
});

test("the card being read, light and dark", async ({ scan }) => {
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.capture("scan-processing.png", { maskScanAnimation: true });
  await scan.switchToDark();
  await scan.capture("scan-processing-dark.png", { maskScanAnimation: true });
});

test("a failed scan", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanFailed();
  await scan.capture("scan-failed.png");
});

test("a failed scan that names the hole it couldn't read", async ({ scan }) => {
  await scan.open({ unreadCard: UNREAD_HOLE });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesWholeFailure(unreadCardMessage(UNREAD_HOLE));
  await scan.capture("scan-failed-hole.png");
});

test("a failed scan that names the photo to replace, light and dark", async ({ scan }) => {
  await scan.open({ unreadCard: SECOND_PHOTO_UNREAD });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesPhotosToReplace(2);
  await scan.capture("scan-failed-photo.png");
  await scan.switchToDark();
  await scan.capture("scan-failed-photo-dark.png");
});

test("two photos that don't go together", async ({ scan }) => {
  await scan.open({ unreadCard: TWO_FRONTS });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesPhotosToReplace(1, 2);
  await scan.capture("scan-failed-pair.png");
});

test("choosing which player you are, light and dark", async ({ scan }) => {
  await scan.open({ scanPlayers: twoGolfersNine });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesPlayerSelected(1);
  await scan.capture("scan-choose-player.png");
  await scan.switchToDark();
  await scan.capture("scan-choose-player-dark.png");
});

test("reporting a failed scan", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.seesReportDisclaimer();
  await scan.capture("scan-report-dialog.png");
});

test("the scanned card under review", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.capture("scan-review.png");
});

test("both sides of a card under review", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesCardPhotos("Your scorecard, 1 of 2", "Your scorecard, 2 of 2");
  await scan.capture("scan-review-two-photos.png");
});

test("a card scanned as 9 holes, checked as one nine", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.capture("scan-review-nine.png");
});

test("a back-nine card scanned as 9 holes, front or back", async ({ scan }) => {
  await scan.open({ scan: backNineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNine("back");
  await scan.capture("scan-review-back-nine.png");
});

test("saving with no course, light and dark", async ({ scan }) => {
  const message = "Link a course or type the course name to save this round.";
  await scan.open({ saveError: message });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaveFailed(message);
  await scan.capture("scan-review-no-course.png");
  await scan.switchToDark();
  await scan.capture("scan-review-no-course-dark.png");
});

test("a card with scores the scan wasn't sure of, light and dark", async ({ scan }) => {
  await scan.open({ scan: unsureCard });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScoresToCheck(UNSURE_HOLES);
  await scan.capture("scan-review-to-check.png");
  await scan.switchToDark();
  await scan.capture("scan-review-dark.png");
});

test("a nine with reasons to check, moved to the back nine", async ({ scan }) => {
  await scan.open({ scan: unsureNineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseNine("back");
  await scan.seesScoresToCheck([13]);
  await scan.capture("scan-review-nine-to-check.png");
});

test("a card linked to a saved course", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesLinkedCourse("Pebble Beach");
  await scan.capture("scan-review-linked.png");
});

test("a card whose tee carries a course handicap", async ({ scan }) => {
  await scan.open({ scan: { ...scannedCard, round: scannedTeeCard } });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview("Torrey Pines");
  await scan.capture("scan-review-rated.png");
});

test("the blank card hand entry opens", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.capture("scan-review-blank.png");
});

test("the blank card of nine hand entry opens", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesNine("front");
  await scan.capture("scan-review-blank-nine.png");
});

test("a saved round, light and dark", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.capture("scan-saved.png");
  await scan.switchToDark();
  await scan.capture("scan-saved-dark.png");
});

test("manual entry setup", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.seesSetup();
  await scan.capture("scan-manual-setup.png");
});

test("manual entry under a typed course name", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.seesSetupCourse("Muni Nine");
  await scan.typeTee("Gold");
  await scan.seesTypedTee("Gold");
  await scan.capture("scan-manual-course-named.png");
});

test("manual entry with a course picked", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Pebble");
  await scan.pickSetupCourse("Pebble Beach");
  await scan.seesSetupCourse("Pebble Beach");
  await scan.chooseTee("Blue");
  await scan.seesTee("Blue");
  await scan.capture("scan-manual-course-picked.png");
});

test("a front nine at a new course, with 9 holes chosen for the course", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseCourseHoles(9);
  await scan.seesCourseHoles(9);
  await scan.capture("scan-review-course-holes.png");
});

test("a front nine from a card showing 18 holes", async ({ scan }) => {
  await scan.open({ scan: nineOfEighteenCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoCourseHolesField();
  await scan.capture("scan-review-nine-of-eighteen.png");
});
