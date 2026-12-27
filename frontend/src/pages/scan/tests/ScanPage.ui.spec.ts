import { BACK_SIDE, FRONT_SIDE, test } from "./ScanPage.robot";
import { BACK_HOLES, FRONT_HOLES } from "../../../domain/course";
import { SCAN_SLOW_AFTER_MS } from "../../../domain/scan";
import { strokesToPar, toParLabel } from "../../../domain/score";
import {
  backNineOnlyCourse,
  frontNineOnlyCourse,
  muniNineCourse,
  pebbleBeachCourse,
} from "../../../testing/fixtures/roundDetails";
import {
  BACK_NINE_SCORE,
  NINE_SCORE,
  SCANNED_COURSE_NAME,
  SECOND_PLAYER_SCORE,
  backNineCard,
  cardPlayers,
  GAP_HOLE,
  gappedCard,
  nineCard,
  nineCardWithTee,
  nineOfEighteenCard,
  scannedCard,
  SCORE_ONLY_HOLE,
  shotsCard,
  twoGolfersNine,
  UNSURE_HOLES,
  unsureCard,
  unsureNineCard,
  WORKED_OUT_HOLES,
  workedOutCard,
} from "../../../testing/fixtures/scan";
import {
  NEITHER_PHOTO_READ,
  PHOTOS_THAT_DONT_PAIR,
  REVIEW_REASONS,
  SCAN_LIMIT_REACHED,
  SECOND_PHOTO_UNREAD,
  TWO_FRONTS,
  TWO_PHOTOS_ARE_EIGHTEEN,
  UNREAD_CARDS,
  UNREAD_HOLE,
  unreadCardMessage,
} from "../../../testing/fakes/scanResponses";

const PHOTO_2_UNREAD = "Couldn't read photo 2.";
const NEITHER_READ = "Couldn't read either photo.";
const NOT_TOGETHER = "Couldn't read these photos together.";

const CARD_SCORE = scannedCard.round.hole_scores.reduce((total, score) => total + (score.strokes ?? 0), 0);
const CARD_PAR = scannedCard.round.course!.par!;

test("a picked card is read, then comes back to check", async ({ scan }) => {
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.finishScan();
  await scan.seesReview(SCANNED_COURSE_NAME);
});

test("a checked card saves as a round, and opens it", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedRounds(1);
  await scan.tapViewRound();
  await scan.isAtSavedRound();
});

test("after a save, Scan another opens a fresh card", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.tapScanAnother();
  await scan.seesUpload();
  await scan.seesSavedRounds(1);
});

test("a round that saved but can't be shown still says so, and makes way for the next card", async ({ scan }) => {
  await scan.open({ roundError: "Round not found." });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedWithoutRound();
  await scan.seesSavedRounds(1);
  await scan.tapScanAnother();
  await scan.seesUpload();
});

test("a failed save stays on the card and says why", async ({ scan }) => {
  await scan.open({ saveError: "That round could not be saved." });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaveFailed("That round could not be saved.");
  await scan.seesSavedRounds(0);
});

test("a failed save is cleared once a course is linked on the review", async ({ scan }) => {
  const message = "Link a course or type the course name to save this round.";
  await scan.open({ saveError: message, fullCourses: [pebbleBeachCourse] });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaveFailed(message);
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesLinkedCourse("Pebble Beach");
  await scan.seesNoSaveFailure(message);
});

test("the course field asks for a course, and turns red after saving without one", async ({ scan }) => {
  const message = "Link a course or type the course name to save this round.";
  await scan.open({ saveError: message });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesCourseHint({ invalid: false });
  await scan.tapSave();
  await scan.seesSaveFailed(message);
  await scan.seesCourseHint({ invalid: true });
  await scan.keepCardName(SCANNED_COURSE_NAME);
  await scan.seesNoCourseHint();
});

test("a failed save is cleared once the card's course name is kept", async ({ scan }) => {
  const message = "Link a course or type the course name to save this round.";
  await scan.open({ saveError: message });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaveFailed(message);
  await scan.keepCardName(SCANNED_COURSE_NAME);
  await scan.seesNoSaveFailure(message);
});

test("a course linked on the review is the one the round is saved against", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesLinkedCourse("Pebble Beach");
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourse(pebbleBeachCourse.id!);
});

test("a clean scan has nothing to check", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNothingToCheck();
});

test("scores the scan wasn't sure of are ringed until they're typed over, and saved as typed", async ({ scan }) => {
  await scan.open({ scan: unsureCard });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScoresToCheck(UNSURE_HOLES);
  await scan.typeStrokes(4, 6);
  await scan.seesScoresToCheck([11]);
  await scan.typeStrokes(11, 5);
  await scan.typePutts(2, 1);
  await scan.seesNothingToCheck();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(4, 6);
  await scan.seesSavedStrokes(11, 5);
});

test("a score corrected on a hole the scan worked out has its putts worked out again, and is saved so", async ({ scan }) => {
  await scan.open({ scan: workedOutCard });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScoresToCheck(WORKED_OUT_HOLES);
  await scan.typeStrokes(3, 4);
  await scan.seesScoresToCheck([5, 7]);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(3, 4);
  await scan.seesSavedPutts(3, 3);
  await scan.seesSavedShots(3, 1);
  await scan.seesSavedStrokes(7, 6);
  await scan.seesSavedWithoutWhatWasWorkedOut();
});

test("typed strokes and putts change the round being checked, and are what gets saved", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesRoundScore(CARD_SCORE);
  await scan.typeStrokes(1, 3);
  await scan.seesRoundScore(CARD_SCORE - 2);
  await scan.typePutts(1, 1);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(1, 3);
  await scan.seesSavedPutts(1, 1);
});

test("the card's course name can be kept without linking a course", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.keepCardName(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseName(SCANNED_COURSE_NAME);
});

test("a tee picked from the card's tees is the one saved", async ({ scan }) => {
  const blueTee = { color: "Blue", slope_rating: 128, course_rating: 71.2, hole_yardages: {}, course_handicap: null };
  const teeCard = {
    ...scannedCard,
    round: {
      ...scannedCard.round,
      course: { ...scannedCard.round.course!, tees: [blueTee, { ...blueTee, color: "White", slope_rating: 121 }] },
    },
  };
  await scan.open({ scan: teeCard });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.pickReviewTee("White");
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedTee("White");
});

test("a tee typed in when the card has none is the one saved", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.typeReviewTee("Gold");
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedTee("Gold");
});

test("a failed scan keeps the photo and says why", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanFailed();
});

test("a nine's reasons follow the holes onto the back nine, with the card's name note", async ({ scan }) => {
  await scan.open({ scan: unsureNineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesReasons("2 holes to check", [
    REVIEW_REASONS.nameNotRead, `Hole 2: ${REVIEW_REASONS.puttsOutOfRange}`, `Hole 4: ${REVIEW_REASONS.strokesMissing}`,
  ]);
  await scan.chooseNine("back");
  await scan.seesReasons("2 holes to check", [
    REVIEW_REASONS.nameNotRead, `Hole 11: ${REVIEW_REASONS.puttsOutOfRange}`, `Hole 13: ${REVIEW_REASONS.strokesMissing}`,
  ]);
  await scan.typePutts(11, 1);
  await scan.typeStrokes(13, 6);
  await scan.seesReasons("Check these scores", [REVIEW_REASONS.nameNotRead]);
});

test("a report of an unread hole carries its reason and hole, never the golfer's name", async ({ scan }) => {
  await scan.open({ unreadCard: UNREAD_HOLE, reportStorage: true });
  await scan.chooseScorecard();
  await scan.nameOnCard("Tucker");
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.tapSendReport();
  await scan.seesReportSentFor("HOLE_NOT_READ", [7]);
});

for (const viewport of [{ width: 1280, height: 720 }, { width: 390, height: 844 }, { width: 320, height: 640 }]) {
  test.describe(`at ${viewport.width}px`, () => {
    test.use({ viewport });

    test("the review shows every photo that was read, and just one after one photo", async ({ scan }) => {
      await scan.open();
      await scan.chooseScorecard();
      await scan.tapExtract();
      await scan.seesReview(SCANNED_COURSE_NAME);
      await scan.seesCardPhotos("Your scorecard");

      await scan.open();
      await scan.chooseScorecard();
      await scan.addOtherSideWithItsOwnPicture();
      await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
      await scan.tapExtract();
      await scan.seesReview(SCANNED_COURSE_NAME);
      await scan.seesCardPhotos("Your scorecard, 1 of 2", "Your scorecard, 2 of 2");
      await scan.seesDifferentCardPhotos();
    });

    test("each hole to check says why, until it's corrected", async ({ scan }) => {
      await scan.open({ scan: unsureCard });
      await scan.chooseScorecard();
      await scan.tapExtract();
      await scan.seesReview(SCANNED_COURSE_NAME);
      const conflict = `Hole 11: ${REVIEW_REASONS.breakdownConflict}`;
      const noPutts = `Hole 2: ${REVIEW_REASONS.puttsOutOfRange}`;
      await scan.seesReasons("3 holes to check", [noPutts, `Hole 4: ${REVIEW_REASONS.strokesMissing}`, conflict]);
      await scan.typeStrokes(4, 6);
      await scan.seesReasons("2 holes to check", [noPutts, conflict]);
      await scan.typePutts(11, 1);
      await scan.seesReasons("1 hole to check", [noPutts]);
    });

    test("a failed scan shows the server's whole message", async ({ scan }) => {
      for (const card of UNREAD_CARDS) {
        await scan.open({ unreadCard: card });
        await scan.chooseScorecard();
        await scan.tapExtract();
        await scan.seesWholeFailure(unreadCardMessage(card));
      }
    });

    test("a failed scan of two photos says which one, neither, or that they don't go together", async ({ scan }) => {
      const failures = [
        { card: SECOND_PHOTO_UNREAD, title: PHOTO_2_UNREAD, replace: [2] as const },
        { card: NEITHER_PHOTO_READ, title: NEITHER_READ, replace: [1, 2] as const },
        ...PHOTOS_THAT_DONT_PAIR.map((card) => ({ card, title: NOT_TOGETHER, replace: [1, 2] as const })),
      ];
      for (const { card, title, replace } of failures) {
        await scan.open({ unreadCard: card });
        await scan.chooseScorecard();
        await scan.addOtherSide();
        await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
        await scan.tapExtract();
        await scan.seesWholeFailure(unreadCardMessage(card), title);
        await scan.seesPhotosToReplace(...replace);
      }
    });
  });
}

test("a failed scan reads the same photo again", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanFailed();
  scan.scanWorksNextTime();
  await scan.tapReadAgain();
  await scan.seesReview(SCANNED_COURSE_NAME);
});

test("a failed scan can be reported, and the report says why it failed", async ({ scan }) => {
  await scan.open({ scan: undefined, reportStorage: true });
  await scan.chooseScorecard();
  await scan.seesNoReport();
  await scan.tapExtract();
  await scan.seesScanFailed();
  await scan.tapReportScan();
  await scan.seesReportDisclaimer();
  await scan.tapSendReport();
  await scan.seesReportSent();
});

test("a sent report still shows as sent after leaving the page", async ({ scan }) => {
  await scan.open({ scan: undefined, reportStorage: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.tapSendReport();
  await scan.seesReportSent();
  await scan.leaveTo("Rounds");
  await scan.returnToScan();
  await scan.seesReportStillSent();
});

test("a report that can't be stored says so, and can be sent again", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.tapSendReport();
  await scan.seesReportNotSaved("Reporting isn't available yet. Your report wasn't saved.");
});

test("a new photo clears the report with the failed read", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanFailed();
  await scan.chooseAnotherPhotoAfterFailure();
  await scan.seesNoReport();
});

test("a course's Scan a round opens the upload with that course picked, and the read uses it", async ({ scan }) => {
  await scan.openFromCourse(pebbleBeachCourse);
  await scan.seesPresetCourse("Pebble Beach");
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanSentFor(pebbleBeachCourse.id ?? "");
  await scan.seesReview(SCANNED_COURSE_NAME);
});

test("a read can be cancelled, back to the same photo with nothing wrong", async ({ scan }) => {
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.tapCancelRead();
  await scan.seesChosenCard();
  await scan.seesNoScanFailure();
  await scan.seesNoReport();
});

test("after a cancel, the same photo reads again", async ({ scan }) => {
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.tapCancelRead();
  await scan.seesChosenCard();
  await scan.finishScan();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
});

test("a long read says it's taking longer than usual, and can still be cancelled", async ({ scan }) => {
  await scan.holdsTheClock();
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.seesNoSlowNote();
  await scan.waitFor(SCAN_SLOW_AFTER_MS);
  await scan.seesReadTakingLong();
  await scan.tapCancelRead();
  await scan.seesChosenCard();
  await scan.seesNoScanFailure();
});

test("a scan still running when the golfer leaves is there when they come back", async ({ scan }) => {
  await scan.open({ holdScan: true });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.leaveTo("Rounds");
  await scan.returnToScan();
  await scan.seesProcessing();
  await scan.finishScan();
  await scan.seesReview(SCANNED_COURSE_NAME);
});

test("starting over from the review goes back to an empty upload", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapStartOver();
  await scan.seesUpload();
});

test("a card with putts and shots to green asks for its rows' order", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.seesRowOrder(["Score", "Putts", "Shots to Green"]);
});

test("the scan is told the golfer's name, the scores to par, and the card's rows in order", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.nameOnCard("Tucker");
  await scan.scoresWrittenToPar();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.dragRow("Shots to Green", "Putts");
  await scan.seesRowOrder(["Score", "Shots to Green", "Putts"]);
  await scan.dragNameTo("Putts");
  await scan.seesNameBeside("Putts");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScanNote(
    "my name is Tucker. scores written to par. name on putts row. row order: score, shots to green, putts",
  );
});

test("Name goes back beside the score when its row comes off the card, as the note says", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.dragRow("Putts", "Score");
  await scan.dragNameTo("Shots to Green");
  await scan.seesNameBeside("Shots to Green");
  await scan.markOnCard("Shots to green");
  await scan.seesNameBeside("Score");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScanNote("name on score row. row order: putts, score");
});

test("another photo takes the picked one's place", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.chooseAnotherPhoto();
  await scan.seesChosenCard("another-card.jpg");
});

test("a failed read makes another photo the main button, which clears it", async ({ scan }) => {
  await scan.open({ scan: undefined });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesScanFailed();
  await scan.chooseAnotherPhotoAfterFailure();
  await scan.seesChosenCard("another-card.jpg");
  await scan.seesNoScanFailure();
});

test("another photo after a failed read keeps the course and name", async ({ scan }) => {
  await scan.openFromCourse(pebbleBeachCourse, { scan: undefined });
  await scan.chooseScorecard();
  await scan.nameOnCard("Tucker");
  await scan.tapExtract();
  await scan.seesScanFailed();
  await scan.chooseAnotherPhotoAfterFailure();
  await scan.seesChosenCard("another-card.jpg");
  await scan.seesNoScanFailure();
  await scan.seesPresetCourse("Pebble Beach");
  await scan.seesNameOnCard("Tucker");
});

test("a course can be picked ahead of the scan, and cleared", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesPresetCourse("Pebble Beach");
  await scan.clearPresetCourse();
});

test("entering scores by hand skips the photo and opens a blank card", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.seesSetup();
  await scan.startEntering();
  await scan.seesBlankCard();
});

test("going back to scanning from manual entry brings back the drop zone", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.seesSetup();
  await scan.chooseScanMode();
  await scan.seesUpload();
});

test("a score typed by hand is the one that gets saved", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(1, 5);
});

test("a course and a tee chosen before entering scores by hand are the ones saved", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Pebble");
  await scan.pickSetupCourse("Pebble Beach");
  await scan.seesSetupCourse("Pebble Beach");
  await scan.chooseTee("Blue");
  await scan.seesTee("Blue");
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesLinkedCourse("Pebble Beach");
  await scan.typeStrokes(1, 4);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourse(pebbleBeachCourse.id!);
  await scan.seesSavedTee("Blue");
});

test("a typed course name and tee are kept when the search finds nothing", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.seesSetupCourse("Muni Nine");
  await scan.typeTee("Gold");
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseName("Muni Nine");
  await scan.seesSavedTee("Gold");
});

test("a typed course name can be edited, and a picked course changed", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.changeSetupCourse("Link course");
  await scan.seesSetupSearch("Muni Nine");
  await scan.searchSetupCourse("Pebble");
  await scan.pickSetupCourse("Pebble Beach");
  await scan.seesSetupCourse("Pebble Beach");
  await scan.changeSetupCourse("Change course");
  await scan.seesSetupSearch("");
});

test("a saved round shows its score against par, and shares as an image", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedScore(CARD_SCORE, toParLabel(strokesToPar(CARD_SCORE, CARD_PAR))!);
  await scan.tapShare();
  await scan.seesSharedImage("scorecard-half-moon-bay-golf-links.png");
});

test("a hole left blank shows how many holes the card has, until it is filled in", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoReviewProgress();
  await scan.clearHole(5, ["strokes", "putts"]);
  await scan.seesReviewProgress("17/18");
  await scan.typeStrokes(5, 4);
  await scan.typePutts(5, 2);
  await scan.seesNoReviewProgress();
});

test("a round saved with a blank hole says how many holes it has and that it doesn't count yet", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.clearHole(5, ["strokes", "putts"]);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedProgress(
    "17/18",
    "Saved with 17 of 18 holes. It won't count toward your handicap or scoring average until every hole has a score.",
  );
});

test("a nine saved with a blank hole is out of 9, and a finished round says nothing", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.clearHole(3, ["strokes", "putts"]);
  await scan.seesReviewProgress("8/9");
  await scan.tapSave();
  await scan.seesSavedProgress(
    "8/9",
    "Saved with 8 of 9 holes. It won't count toward your handicap or scoring average until every hole has a score.",
  );
});

test("a finished round is saved with no tag and no note", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedWithoutProgress();
});

test("a card scanned as 9 holes tells the scan so, is checked as one nine, and saves as the front nine", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesScanNote("no putts recorded. 9 holes played");
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesHoles(FRONT_HOLES);
  await scan.seesRoundScore(NINE_SCORE);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("front");
});

test("a back-nine card scanned as 9 holes opens on the back nine and saves it", async ({ scan }) => {
  await scan.open({ scan: backNineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNine("back");
  await scan.seesHoles(BACK_HOLES);
  await scan.seesRoundScore(BACK_NINE_SCORE);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesSavedHoles(BACK_HOLES);
});

test("picking the back nine renumbers a scanned front nine onto holes 10 to 18, and saves the back nine", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNine("front");
  await scan.chooseNine("back");
  await scan.seesHoles(BACK_HOLES);
  await scan.seesRoundScore(NINE_SCORE);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesSavedHoles(BACK_HOLES);
  await scan.seesSavedStrokes(10, nineCard.round.hole_scores[0].strokes!);
});

const PLAYERS_SHOWN = cardPlayers.map(({ player, holes }) => ({ player, strokes: holes.map((hole) => hole.strokes) }));

test("a card whose golfer can't be found asks which player you are, with Player 1 selected, and reads it as it is", async ({
  scan,
}) => {
  await scan.open({ scanPlayers: twoGolfersNine });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesPlayerChoice(PLAYERS_SHOWN);
  await scan.seesPlayerSelected(1);
  await scan.confirmPlayer(1);
  await scan.seesScanNote("no putts recorded. I am player 1");
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesRoundScore(NINE_SCORE);
});

test("switching the choice to Player 2 reads their nine once confirmed, and saves it", async ({ scan }) => {
  await scan.open({ scanPlayers: twoGolfersNine });
  await scan.chooseScorecard();
  await scan.nameOnCard("G");
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesPlayerChoice(PLAYERS_SHOWN);
  await scan.seesNoReport();
  await scan.selectPlayer(2);
  await scan.seesPlayerSelected(2);
  await scan.seesScansSent(1);
  await scan.confirmPlayer(2);
  await scan.seesScanNote("my name is G. no putts recorded. 9 holes played. I am player 2");
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesRoundScore(SECOND_PLAYER_SCORE);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("front");
});

test("the player choice goes back to the card, to scan again", async ({ scan }) => {
  await scan.open({ scanPlayers: twoGolfersNine });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesPlayerChoice(PLAYERS_SHOWN);
  await scan.tapBackFromPlayers();
  await scan.seesChosenCard();
  await scan.seesNoScanFailure();
});

test("a card scanned as 18 holes saves with no nine", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.chooseHoles(18);
  await scan.tapExtract();
  await scan.seesScanNote("no putts recorded");
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoNineChoice();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine(null);
});

test("9 holes entered by hand opens a card of nine and saves as the front nine", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.seesSetup();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesHoles(FRONT_HOLES);
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("front");
  await scan.seesSavedStrokes(1, 5);
});

test("9 holes entered by hand can be the back nine", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesNine("front");
  await scan.chooseNine("back");
  await scan.seesHoles(BACK_HOLES);
  await scan.typeStrokes(10, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesSavedHoles(BACK_HOLES);
  await scan.seesSavedStrokes(10, 5);
});

test("a back nine linked to a nine-hole course goes onto its holes, with no front or back to pick, and saves as the nine", async ({
  scan,
}) => {
  await scan.open({ scan: backNineCard, fullCourses: [muniNineCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNine("back");
  await scan.searchCourse("Muni");
  await scan.pickCourse("Muni Nine");
  await scan.seesLinkedCourse("Muni Nine");
  await scan.seesNoNineChoice();
  await scan.seesHoles(FRONT_HOLES);
  await scan.seesRoundScore(BACK_NINE_SCORE);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourse(muniNineCourse.id!);
  await scan.seesSavedNine("front");
  await scan.seesSavedHoles(FRONT_HOLES);
});

test("the back nine picked from a card read on both nines keeps its scores when a nine-hole course is linked", async ({ scan }) => {
  await scan.open({ scan: scannedCard, fullCourses: [muniNineCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseNine("back");
  await scan.typeStrokes(10, 8);
  await scan.searchCourse("Muni");
  await scan.pickCourse("Muni Nine");
  await scan.seesNoNineChoice();
  await scan.seesHoles(FRONT_HOLES);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("front");
  await scan.seesSavedStrokes(1, 8);
  await scan.seesSavedStrokes(2, scannedCard.round.hole_scores[10].strokes!);
});

const HALF_FILLED = {
  shotsAndPutts: (hole: number) => `Hole ${hole}: add the shots to green and putts.`,
  shots: (hole: number) => `Hole ${hole}: add the shots to green.`,
  putts: (hole: number) => `Hole ${hole}: add the putts.`,
  score: (hole: number) => `Hole ${hole}: add the score.`,
};

test("a gap in a scan is filled from shots to green and putts, and a hole cleared completely saves blank", async ({ scan }) => {
  await scan.open({ scan: gappedCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesReasons("2 holes to check", [
    `Hole ${GAP_HOLE}: ${REVIEW_REASONS.strokesMissing}`, HALF_FILLED.shotsAndPutts(SCORE_ONLY_HOLE),
  ]);
  await scan.typeShots(GAP_HOLE, 3);
  await scan.seesReasons("2 holes to check", [HALF_FILLED.putts(GAP_HOLE), HALF_FILLED.shotsAndPutts(SCORE_ONLY_HOLE)]);
  await scan.seesSaveWaiting();
  await scan.typePutts(GAP_HOLE, 2);
  await scan.seesHoleFigures(GAP_HOLE, { strokes: "5", putts: "2", shots: "3" });
  await scan.seesReasons("1 hole to check", [HALF_FILLED.shotsAndPutts(SCORE_ONLY_HOLE)]);
  await scan.typeShots(SCORE_ONLY_HOLE, 6);
  await scan.seesHoleFigures(SCORE_ONLY_HOLE, { strokes: "6", putts: "0", shots: "6" });
  await scan.seesNothingToCheck();
  await scan.clearHole(12, ["strokes"]);
  await scan.seesReasons("1 hole to check", [HALF_FILLED.score(12)]);
  await scan.seesSaveWaiting();
  await scan.clearHole(12, ["putts"]);
  await scan.seesReasons("1 hole to check", [HALF_FILLED.putts(12)]);
  await scan.clearHole(12, ["shots"]);
  await scan.seesNothingToCheck();
  await scan.seesSaveReady();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(GAP_HOLE, 5);
  await scan.seesSavedPutts(GAP_HOLE, 2);
  await scan.seesSavedShots(GAP_HOLE, 3);
  await scan.seesSavedPutts(SCORE_ONLY_HOLE, 0);
  await scan.seesSavedBlankHole(12);
});

test("each half-filled hole says what is missing, and waits to be saved until it is filled or cleared", async ({ scan }) => {
  await scan.open({ scan: shotsCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNothingToCheck();
  await scan.clearHole(3, ["shots", "putts"]);
  await scan.clearHole(6, ["strokes", "shots"]);
  await scan.clearHole(8, ["strokes", "putts"]);
  await scan.seesReasons("3 holes to check", [
    HALF_FILLED.shotsAndPutts(3), HALF_FILLED.shots(6), HALF_FILLED.putts(8),
  ]);
  await scan.seesSaveWaiting();
  await scan.typeShots(3, 1);
  await scan.typeStrokes(6, 4);
  await scan.clearHole(8, ["shots"]);
  await scan.seesNothingToCheck();
  await scan.seesHoleFigures(3, { strokes: "3", putts: "", shots: "1" });
  await scan.seesHoleFigures(6, { strokes: "4", putts: "2", shots: "" });
  await scan.seesSaveReady();
});

test("zero putts is a value: typed alone it still asks for the shots to green", async ({ scan }) => {
  await scan.open({ scan: shotsCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.clearHole(6, ["strokes", "shots", "putts"]);
  await scan.seesNothingToCheck();
  await scan.typePutts(6, 0);
  await scan.seesReasons("1 hole to check", [HALF_FILLED.shots(6)]);
  await scan.seesSaveWaiting();
  await scan.typeShots(6, 3);
  await scan.typeStrokes(6, 3);
  await scan.seesNothingToCheck();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(6, 3);
  await scan.seesSavedPutts(6, 0);
});

test("putts alone on a card that records no shots asks for the score", async ({ scan }) => {
  await scan.open({ scan: scannedCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoShotsInputs();
  await scan.clearHole(6, ["strokes"]);
  await scan.seesReasons("1 hole to check", [HALF_FILLED.score(6)]);
  await scan.seesSaveWaiting();
  await scan.typeStrokes(6, 4);
  await scan.seesNothingToCheck();
  await scan.seesSaveReady();
});

test("a hole with a score and nothing else saves when the card records only the score", async ({ scan }) => {
  await scan.open({ scan: shotsCard });
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoShotsInputs();
  await scan.clearHole(3, ["putts"]);
  await scan.seesNothingToCheck();
  await scan.tapSave();
  await scan.seesSaved();
});

test("shots to green can be typed only when the card records them", async ({ scan }) => {
  await scan.open({ scan: shotsCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Shots to green");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesShotsInputs(18);
});

test("a hole filled in by hand with only its putts still saves, as before", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesNoShotsInputs();
  await scan.typePutts(1, 2);
  await scan.typeStrokes(2, 5);
  await scan.seesNothingToCheck();
  await scan.seesSaveReady();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedPutts(1, 2);
  await scan.seesSavedStrokes(2, 5);
});

const FRONT_PARS = frontNineOnlyCourse.holes.map((hole) => hole.par);

test("a back nine typed at a course with only the front known sends no pars or yards for holes 10 to 18", async ({ scan }) => {
  await scan.open({ fullCourses: [frontNineOnlyCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Front Nine");
  await scan.pickSetupCourse("Front Nine Links");
  await scan.chooseTee("Blue");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesHoles(FRONT_HOLES);
  await scan.seesParsOnTheCard(FRONT_PARS);
  await scan.chooseNine("back");
  await scan.seesHoles(BACK_HOLES);
  await scan.seesParsOnTheCard(BACK_HOLES.map(() => null));
  await scan.typeStrokes(10, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesSavedHoles(BACK_HOLES);
  await scan.seesNoCardFactsSavedOn(BACK_HOLES);
});

test("18 holes typed at a course with the front known has 18 rows, pars only on the front", async ({ scan }) => {
  await scan.open({ fullCourses: [frontNineOnlyCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Front Nine");
  await scan.pickSetupCourse("Front Nine Links");
  await scan.chooseTee("Blue");
  await scan.startEntering();
  await scan.seesHoles([...FRONT_HOLES, ...BACK_HOLES]);
  await scan.seesParsOnTheCard(FRONT_PARS, BACK_HOLES.map(() => null));
});

test("9 holes typed at a course with only the back known has nine rows", async ({ scan }) => {
  await scan.open({ fullCourses: [backNineOnlyCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Back Nine");
  await scan.pickSetupCourse("Back Nine Links");
  await scan.chooseTee("Blue");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesHoles(FRONT_HOLES);
  await scan.seesParsOnTheCard(FRONT_HOLES.map(() => null));
});

test("a front nine scanned from a card printing one nine, switched to the back nine and then given a course with the front known, sends no pars, stroke indexes or yards for 10 to 18", async ({
  scan,
}) => {
  await scan.open({ scan: nineCardWithTee, fullCourses: [frontNineOnlyCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseNine("back");
  await scan.seesParsOnTheCard(nineCard.round.course!.holes.map((hole) => hole.par));
  await scan.searchCourse("Front Nine");
  await scan.pickCourse("Front Nine Links");
  await scan.seesLinkedCourse("Front Nine Links");
  await scan.seesHoles(BACK_HOLES);
  await scan.seesParsOnTheCard(BACK_HOLES.map(() => null));
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourse(frontNineOnlyCourse.id!);
  await scan.seesSavedNine("back");
  await scan.seesSavedHoles(BACK_HOLES);
  await scan.seesNoCardFactsSavedOn(BACK_HOLES);
});

test("the same card with the course picked first, then the back nine chosen, sends no pars, stroke indexes or yards for 10 to 18", async ({
  scan,
}) => {
  await scan.open({ scan: nineCardWithTee, fullCourses: [frontNineOnlyCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.searchCourse("Front Nine");
  await scan.pickCourse("Front Nine Links");
  await scan.seesLinkedCourse("Front Nine Links");
  await scan.chooseNine("back");
  await scan.seesHoles(BACK_HOLES);
  await scan.seesParsOnTheCard(BACK_HOLES.map(() => null));
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesNoCardFactsSavedOn(BACK_HOLES);
});

test("a card printing 18 holes read as the front nine moves to the back nine with its scores and nothing else", async ({
  scan,
}) => {
  await scan.open({ scan: nineOfEighteenCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseNine("back");
  await scan.seesParsOnTheCard(BACK_HOLES.map(() => null));
  await scan.seesRoundScore(NINE_SCORE);
  await scan.chooseNine("front");
  await scan.seesParsOnTheCard(nineCard.round.course!.holes.map((hole) => hole.par));
  await scan.chooseNine("back");
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedStrokes(10, nineCard.round.hole_scores[0].strokes!);
  await scan.seesNoCardFactsSavedOn(BACK_HOLES);
});

test("a card printing one nine keeps its pars and yards as the other nine's when no course is picked, and loses them when a half-known course is, and gets them back when it is changed", async ({
  scan,
}) => {
  await scan.open({ scan: nineCardWithTee, fullCourses: [frontNineOnlyCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseNine("back");
  await scan.seesParsOnTheCard(nineCard.round.course!.holes.map((hole) => hole.par));
  await scan.searchCourse("Front Nine");
  await scan.pickCourse("Front Nine Links");
  await scan.seesParsOnTheCard(BACK_HOLES.map(() => null));
  await scan.changeCourse();
  await scan.seesParsOnTheCard(nineCard.round.course!.holes.map((hole) => hole.par));
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesCardFactsSavedOn(BACK_HOLES);
});

test("a front nine at a new course asks for the course's holes with 18 chosen, and saves without sending it", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesCourseHoles(18);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("front");
  await scan.seesSavedCourseHoles(null);
});

test("a course's holes changed to 9 are sent as 9", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseCourseHoles(9);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(9);
});

test("a course's holes changed to 9 and back to 18 are not sent", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseCourseHoles(9);
  await scan.chooseCourseHoles(18);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(null);
});

test("a card showing 18 holes doesn't ask for the course's holes, and sends 18", async ({ scan }) => {
  await scan.open({ scan: nineOfEighteenCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNine("front");
  await scan.seesNoCourseHolesField();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(18);
});

test("a back nine doesn't ask for the course's holes, and the front nine asks again", async ({ scan }) => {
  await scan.open({ scan: nineCard });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseCourseHoles(9);
  await scan.chooseNine("back");
  await scan.seesNoCourseHolesField();
  await scan.chooseNine("front");
  await scan.seesCourseHoles(9);
  await scan.chooseNine("back");
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine("back");
  await scan.seesSavedCourseHoles(null);
});

test("a saved course doesn't ask for the course's holes, and the field comes back when it is changed", async ({ scan }) => {
  await scan.open({ scan: nineCard, fullCourses: [pebbleBeachCourse] });
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.chooseCourseHoles(9);
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesLinkedCourse("Pebble Beach");
  await scan.seesNoCourseHolesField();
  await scan.changeCourse();
  await scan.seesCourseHoles(9);
  await scan.searchCourse("Pebble");
  await scan.pickCourse("Pebble Beach");
  await scan.seesNoCourseHolesField();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourse(pebbleBeachCourse.id!);
  await scan.seesSavedCourseHoles(null);
});

test("an 18-hole card doesn't ask for the course's holes", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoCourseHolesField();
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(null);
});

test("9 holes entered by hand at a typed course ask for the course's holes, and send 9 when changed", async ({ scan }) => {
  await scan.open();
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesCourseHoles(18);
  await scan.chooseCourseHoles(9);
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(9);
});

test("changing a hand-entered round from a saved 18 to a new course asks for its holes, and sends 9", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Pebble");
  await scan.pickSetupCourse("Pebble Beach");
  await scan.chooseTee("Blue");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesNoCourseHolesField();
  await scan.changeCourse();
  await scan.searchCourse("Muni Nine");
  await scan.keepTypedCourse("Muni Nine");
  await scan.chooseCourseHoles(9);
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(9);
});

test("9 holes entered by hand at a saved course don't ask for the course's holes", async ({ scan }) => {
  await scan.open({ fullCourses: [pebbleBeachCourse] });
  await scan.chooseManualEntry();
  await scan.searchSetupCourse("Pebble");
  await scan.pickSetupCourse("Pebble Beach");
  await scan.chooseTee("Blue");
  await scan.chooseHoles(9);
  await scan.startEntering();
  await scan.seesBlankCard();
  await scan.seesNoCourseHolesField();
  await scan.typeStrokes(1, 5);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedCourseHoles(null);
});

test("the front and back of a card are each read once, sent together, and save as one 18-hole round", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE]);
  await scan.seesScansSent(1);
  await scan.seesPhotosSentTogether(FRONT_SIDE, BACK_SIDE);
  await scan.seesHoles([...FRONT_HOLES, ...BACK_HOLES]);
  await scan.tapSave();
  await scan.seesSaved();
  await scan.seesSavedNine(null);
  await scan.seesSavedHoles([...FRONT_HOLES, ...BACK_HOLES]);
});

test("one photo is still read once and sent alone", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE]);
  await scan.seesScansSent(1);
  await scan.seesPhotoSentAlone(FRONT_SIDE);
});

test("the other side can be added to a 9-hole round, which makes it 18 until the photo is removed", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.seesAddOtherSide();
  await scan.chooseHoles(9);
  await scan.seesAddOtherSide();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.seesEighteenFromTwoPhotos();
  await scan.removePhoto(2);
  await scan.seesOnlyPhoto(FRONT_SIDE);
  await scan.seesHolesChosen(9);
  await scan.seesAddOtherSide();
});

test("two photos never say 9 holes were played, even when 9 was picked first", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.chooseHoles(9);
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesScanNote("no putts recorded");
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNoNineChoice();
  await scan.seesHoles([...FRONT_HOLES, ...BACK_HOLES]);
});

test("either photo can be replaced, and removing the first leaves the second", async ({ scan }) => {
  await scan.open();
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.replacePhoto(1, "new-front.jpg");
  await scan.seesTwoPhotos("new-front.jpg", BACK_SIDE);
  await scan.replacePhoto(2, "new-back.jpg");
  await scan.seesTwoPhotos("new-front.jpg", "new-back.jpg");
  await scan.removePhoto(1);
  await scan.seesOnlyPhoto("new-back.jpg");
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotoSentAlone("new-back.jpg");
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, "new-front.jpg", "new-back.jpg"]);
});

test("cancelling while both photos are read sends nothing, and reading again reads neither twice", async ({ scan }) => {
  await scan.open({ holdPhotoReads: true });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.tapCancelRead();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.seesNoScanFailure();
  await scan.finishPhotoReads();
  await scan.seesScansSent(0);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesScansSent(1);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE]);
});

test("two photos still being read when the golfer leaves are a card to check when they come back", async ({ scan }) => {
  await scan.open({ holdPhotoReads: true });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesProcessing();
  await scan.leaveTo("Rounds");
  await scan.returnToScan();
  await scan.seesProcessing();
  await scan.finishPhotoReads();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE]);
  await scan.seesScansSent(1);
});

test("a photo that can't be read says why, keeps both photos, and only it is read again", async ({ scan }) => {
  const refusal = "This file has more text than a scorecard. Try a photo of just the card.";
  await scan.open({ unreadPhotos: { [BACK_SIDE]: refusal } });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(refusal, PHOTO_2_UNREAD);
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, BACK_SIDE]);
  await scan.seesScansSent(0);
  scan.photosReadNextTime();
  await scan.tapReadBothAgain();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, BACK_SIDE, BACK_SIDE]);
  await scan.seesPhotosSentTogether(FRONT_SIDE, BACK_SIDE);
});

test("two photos on a picked nine-hole course show the server's reason, with both photos kept", async ({ scan }) => {
  await scan.openFromCourse(muniNineCourse);
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(TWO_PHOTOS_ARE_EIGHTEEN);
  await scan.seesPhotosToReplace();
  await scan.seesNoReport();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.seesPresetCourse("Muni Nine");
});

test("the player picked from two photos is read from the same two texts", async ({ scan }) => {
  await scan.open({ scanPlayers: twoGolfersNine });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesPlayerSelected(1);
  await scan.selectPlayer(2);
  await scan.confirmPlayer(2);
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesRoundScore(SECOND_PLAYER_SCORE);
  await scan.seesScanNote("no putts recorded. I am player 2");
  await scan.seesPhotosSentTogether(FRONT_SIDE, BACK_SIDE);
  await scan.seesScansSent(2);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE]);
});

test("the rows marked on the card still decide what a half-filled hole asks for with two photos", async ({ scan }) => {
  await scan.open({ scan: shotsCard });
  await scan.chooseScorecard();
  await scan.markOnCard("Putts");
  await scan.markOnCard("Shots to green");
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesNothingToCheck();
  await scan.clearHole(12, ["strokes", "shots"]);
  await scan.seesReasons("1 hole to check", [HALF_FILLED.shots(12)]);
  await scan.seesSaveWaiting();
  await scan.typeStrokes(12, 5);
  await scan.seesSaveReady();
});

test("a photo without its hole numbers is the only one replaced, and the only one read again", async ({ scan }) => {
  await scan.open({ unreadCard: SECOND_PHOTO_UNREAD, reportStorage: true });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(unreadCardMessage(SECOND_PHOTO_UNREAD), PHOTO_2_UNREAD);
  await scan.seesPhotosToReplace(2);
  await scan.tapReportScan();
  await scan.tapSendReport();
  await scan.seesReportsSentFor("HOLE_NUMBERS_NOT_FOUND", 1);
  await scan.replacePhoto(2, "new-back.jpg");
  await scan.seesTwoPhotos(FRONT_SIDE, "new-back.jpg");
  await scan.seesNoScanFailure();
  await scan.seesNoReport();
  scan.cardReadsNextTime();
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, "new-back.jpg"]);
  await scan.seesPhotosSentTogether(FRONT_SIDE, "new-back.jpg");
  await scan.seesScansSent(2);
});

test("a first photo whose own read fails is named and replaced, and the second isn't read again", async ({ scan }) => {
  const refusal = "File too large. Maximum size is 20 MB.";
  await scan.open({ unreadPhotos: { [FRONT_SIDE]: { status: 413, body: { detail: refusal } } } });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(refusal, "Couldn't read photo 1.");
  await scan.seesPhotosToReplace(1);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, FRONT_SIDE]);
  await scan.replacePhoto(1, "new-front.jpg");
  await scan.seesTwoPhotos("new-front.jpg", BACK_SIDE);
  await scan.tapExtract();
  await scan.seesReview(SCANNED_COURSE_NAME);
  await scan.seesPhotosRead([FRONT_SIDE, BACK_SIDE, FRONT_SIDE, "new-front.jpg"]);
  await scan.seesPhotosSentTogether("new-front.jpg", BACK_SIDE);
  await scan.seesScansSent(1);
});

test("two photos that each fail on their own are both named, each with its own reason", async ({ scan }) => {
  await scan.open({
    unreadPhotos: { [FRONT_SIDE]: "This file has more text than a scorecard.", [BACK_SIDE]: "Invalid or unreadable image upload." },
  });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(
    "Photo 1: This file has more text than a scorecard. Photo 2: Invalid or unreadable image upload.", NEITHER_READ,
  );
  await scan.seesPhotosToReplace(1, 2);
  await scan.seesScansSent(0);
});

test("two fronts are both reported with one tap, and only the report that wasn't saved is sent again", async ({ scan }) => {
  await scan.open({ unreadCard: TWO_FRONTS, reportStorage: true, failedReports: 1 });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.seesReportDisclaimer("both photos");
  await scan.tapSendReport();
  await scan.seesReportNotSaved("Your report wasn't saved. Please try again.");
  await scan.tapSendReport();
  await scan.seesOnlyTheUnsavedReportSentAgain();
});

test("both reports of a pair are sent once each when they save", async ({ scan }) => {
  await scan.open({ unreadCard: TWO_FRONTS, reportStorage: true });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.tapReportScan();
  await scan.tapSendReport();
  await scan.seesReportsSentFor("TWO_FRONT_NINES", 2);
});

test("the scan limit names no photo and offers no report", async ({ scan }) => {
  await scan.open({ unreadPhotos: { [BACK_SIDE]: { status: 429, body: { detail: SCAN_LIMIT_REACHED } } } });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(SCAN_LIMIT_REACHED);
  await scan.seesPhotosToReplace();
  await scan.seesNoReport();
});

test("removing the good photo leaves the failed one alone, with no failure, report or photo number", async ({ scan }) => {
  await scan.open({ unreadCard: SECOND_PHOTO_UNREAD });
  await scan.chooseScorecard();
  await scan.addOtherSide();
  await scan.seesTwoPhotos(FRONT_SIDE, BACK_SIDE);
  await scan.tapExtract();
  await scan.seesWholeFailure(unreadCardMessage(SECOND_PHOTO_UNREAD), PHOTO_2_UNREAD);
  await scan.removePhoto(1);
  await scan.seesOnlyPhoto(BACK_SIDE);
  await scan.seesNoScanFailure();
  await scan.seesNoReport();
  await scan.seesNoPhotoNumber();
});
