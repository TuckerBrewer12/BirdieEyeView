import { test } from "./RoundDetailPage.robot";
import { searchableCourses } from "../../../../testing/fixtures/courses";
import {
  halfMoonBayCourse,
  halfMoonBayRound,
  pebbleBeachCourse,
  ratedHalfMoonBayCourse,
  ratedHalfMoonBayRound,
  roundComparison,
  firstRoundComparison,
  scannedRound,
} from "../../../../testing/fixtures/roundDetails";
import { storedRounds } from "../../../../testing/fixtures/rounds";

test("shows the course name and score", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.seesNoHandicapAfter();
});

test("shows the handicap index after the round when the server sends it, and not while editing", async ({
  roundDetail,
}) => {
  await roundDetail.open(halfMoonBayRound, {
    fullCourses: [halfMoonBayCourse],
    handicapEffects: { [halfMoonBayRound.id ?? ""]: { index_after: 12.4, index_change: -0.3 } },
  });
  await roundDetail.seesHandicapAfter("12.4");
  await roundDetail.tapEdit();
  await roundDetail.seesNoHandicapAfter();
});

test("a hit green clears itself once the putts rule it out, and Hit is skipped then", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.seesGreen(6, "hit");
  await roundDetail.typePutts(6, 1);
  await roundDetail.seesGreen(6, "missed");
  await roundDetail.tapGreen(6);
  await roundDetail.seesGreen(6, "not recorded");
  await roundDetail.tapGreen(6);
  await roundDetail.seesGreen(6, "missed");
});

test("shows the net score the server works out off the golfer's index", async ({ roundDetail }) => {
  await roundDetail.open(ratedHalfMoonBayRound, { fullCourses: [ratedHalfMoonBayCourse] });
  await roundDetail.seesScore(78);
  await roundDetail.seesNet(66, 12);
});

test("a hole cleared in edit mode takes the net score away until it is saved", async ({ roundDetail }) => {
  await roundDetail.open(ratedHalfMoonBayRound, { fullCourses: [ratedHalfMoonBayCourse] });
  await roundDetail.seesNet(66, 12);
  await roundDetail.tapEdit();
  await roundDetail.clearStrokes(1);
  await roundDetail.seesNoNet();
});

test("edit then cancel returns to the view actions", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.tapCancelEdit();
  await roundDetail.seesViewActions();
});

test("a hole's score typed in edit mode is kept after saving", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.seesScore(78);
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(1, 7);
  await roundDetail.tapSave();
  await roundDetail.seesScore(80);
});

test("a hole's score cleared in edit mode stays cleared after saving", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.seesScore(78);
  await roundDetail.tapEdit();
  await roundDetail.clearStrokes(1);
  await roundDetail.tapSave();
  await roundDetail.seesScore(73);
});

test("a tee picked in edit mode is kept after saving", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.seesTee("Blue");
  await roundDetail.tapEdit();
  await roundDetail.tapTee("White");
  await roundDetail.tapSave();
  await roundDetail.seesTee("White");
});

test("a tee typed on a round with no course tees is kept after saving", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound);
  await roundDetail.tapEdit();
  await roundDetail.typeTee("White");
  await roundDetail.tapSave();
  await roundDetail.seesTee("White");
});

test("delete confirm then cancel leaves the round", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapDelete();
  await roundDetail.seesDeleteConfirm();
  await roundDetail.cancelDelete();
  await roundDetail.seesCourse("Half Moon Bay");
});

test("delete confirm then yes returns to the list", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, {
    rounds: storedRounds,
    fullCourses: [halfMoonBayCourse],
  });
  await roundDetail.tapDelete();
  await roundDetail.seesDeleteConfirm();
  await roundDetail.confirmDelete();
  await roundDetail.isAtRounds();
});

test("course-link panel opens", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound);
  await roundDetail.tapLinkCourse();
  await roundDetail.seesLinkPanel();
});

test("linking a course updates the round and hides the link button", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound, {
    courses: searchableCourses,
    fullCourses: [pebbleBeachCourse],
  });
  await roundDetail.tapLinkCourse();
  await roundDetail.searchCourses("Pebble");
  await roundDetail.pickCourse("Pebble Beach");
  await roundDetail.seesCourse("Pebble Beach");
  await roundDetail.doesNotSeeLinkCourse();
});

test("a failed link says why and keeps the panel open", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound, {
    courses: searchableCourses,
    fullCourses: [pebbleBeachCourse],
    linkError: "That course is not available.",
  });
  await roundDetail.tapLinkCourse();
  await roundDetail.searchCourses("Pebble");
  await roundDetail.pickCourse("Pebble Beach");
  await roundDetail.seesLinkError("That course is not available.");
  await roundDetail.seesLinkPanel();
  await roundDetail.seesCourse("Scanned Scorecard");
});

test("saving an unmatched name keeps the round on that custom name", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound, { courses: searchableCourses });
  await roundDetail.tapEdit();
  await roundDetail.tapEditCourseName();
  await roundDetail.searchCourses("Torrey Pines");
  await roundDetail.saveAsCustomName("Torrey Pines");
  await roundDetail.seesCustomNameCard("Torrey Pines");
});

test("changing course on a linked round returns to the search field", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.seesLinkedCard("Half Moon Bay");
  await roundDetail.tapChangeCourse();
  await roundDetail.seesCourseSearchField();
});

test("editing the name on a custom-named round returns to the search field", async ({
  roundDetail,
}) => {
  await roundDetail.open(scannedRound);
  await roundDetail.tapEdit();
  await roundDetail.seesCustomNameCard("Scanned Scorecard");
  await roundDetail.tapEditCourseName();
  await roundDetail.seesCourseSearchField();
});

test("keeping the played name goes back to the custom-name card", async ({ roundDetail }) => {
  await roundDetail.open(scannedRound);
  await roundDetail.tapEdit();
  await roundDetail.tapEditCourseName();
  await roundDetail.tapKeepPlayedName("Scanned Scorecard");
  await roundDetail.seesCustomNameCard("Scanned Scorecard");
});

test("vs your average opens on the last 20 and switches window", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse], comparison: roundComparison });
  await roundDetail.seesComparison(
    "Last 20",
    { title: "Score vs your last 20", average: "80.4", gap: "2.4" },
    { label: "Putts", average: "33.1", difference: "\u22121.1" },
  );
  await roundDetail.tapComparisonWindow("Last 5");
  await roundDetail.seesComparison(
    "Last 5",
    { title: "Score vs your last 5", average: "81.4", gap: "3.4" },
    { label: "Putts", average: "33.6", difference: "\u22121.6" },
  );
});

test("a first round has no average to compare with", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse], comparison: firstRoundComparison });
  await roundDetail.seesNoComparisonYet();
});

test("a failed load keeps the title, and Retry brings the round in", async ({ roundDetail }) => {
  await roundDetail.openFailing(halfMoonBayRound, {
    fullCourses: [halfMoonBayCourse],
    roundError: "Could not load this round.",
  });
  await roundDetail.seesLoadError("Could not load this round.");
  await roundDetail.seesRetry();
  roundDetail.loadRecovers();
  await roundDetail.retry();
  await roundDetail.seesCourse("Half Moon Bay");
  await roundDetail.seesScore(78);
});

test("a round that isn't there offers the way back to Rounds, without Retry", async ({ roundDetail }) => {
  await roundDetail.openFailing(halfMoonBayRound, {}, "/rounds/missing");
  await roundDetail.seesLoadError("We couldn't find this round.");
  await roundDetail.seesNoRetry();
  await roundDetail.tapBack();
  await roundDetail.isAtRounds();
});

test("someone else's round reads as not found", async ({ roundDetail }) => {
  await roundDetail.openFailing(halfMoonBayRound, { othersRoundIds: [halfMoonBayRound.id!] });
  await roundDetail.seesLoadError("We couldn't find this round.");
  await roundDetail.seesNoRetry();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("delete asks to confirm and returns to the list", async ({ roundDetail }) => {
    await roundDetail.open(halfMoonBayRound, {
      fullCourses: [halfMoonBayCourse],
      rounds: storedRounds,
    });
    await roundDetail.tapDelete();
    await roundDetail.seesDeleteConfirm();
    await roundDetail.confirmDelete();
    await roundDetail.isAtRounds();
  });

  test("two holes changed in the hole picker are kept after saving", async ({ roundDetail }) => {
    await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
    await roundDetail.tapEdit();
    await roundDetail.tapHole("Hole 5, par 4, score 6");
    await roundDetail.seesHolePicker(5, "Par 4 · Hcp 5");
    await roundDetail.focusIsInHolePicker();
    await roundDetail.seesPickedInHole("Score", "6");
    await roundDetail.pickInHole("Score", "7");
    await roundDetail.stepToHole(6);
    await roundDetail.pickInHole("Score", "5");
    await roundDetail.tapDone();
    await roundDetail.seesFocusOnHole("Hole 6, par 4, score 5");
    await roundDetail.seesScore(80);
    await roundDetail.tapSave();
    await roundDetail.seesScore(80);
  });

  test("the hole picker clears a number tapped again, takes 10 or more, and follows the GIR rule", async ({
    roundDetail,
  }) => {
    await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
    await roundDetail.tapEdit();
    await roundDetail.tapHole("Hole 6, par 4, score 4");
    await roundDetail.seesGreenInHole("Hit");
    await roundDetail.pickGreenInHole("Missed");
    await roundDetail.seesGreenInHole("Missed");
    await roundDetail.pickGreenInHole("Missed");
    await roundDetail.seesGreenInHole(null);
    await roundDetail.pickGreenInHole("Hit");
    await roundDetail.seesGreenInHole("Hit");
    await roundDetail.pickInHole("Putts", "2");
    await roundDetail.seesNothingPickedInHole("Putts");
    await roundDetail.pickInHole("Putts", "1");
    await roundDetail.seesGreenInHole("Missed");
    await roundDetail.seesHitDisabled();
    await roundDetail.pickInHole("Score", "10+");
    await roundDetail.typeInHole("Score, 10 or more", "11");
    await roundDetail.seesPickedInHole("Score", "10+");
    await roundDetail.typeInHole("Score, 10 or more", "1");
    await roundDetail.typeInHole("Score, 10 or more", "12");
    await roundDetail.seesPickedInHole("Score", "10+");
    await roundDetail.tapDone();
    await roundDetail.seesFocusOnHole("Hole 6, par 4, score 12");
  });

  test("Cancel drops what the hole picker changed", async ({ roundDetail }) => {
    await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
    await roundDetail.tapEdit();
    await roundDetail.tapHole("Hole 1, par 4, score 5");
    await roundDetail.pickInHole("Score", "8");
    await roundDetail.tapDone();
    await roundDetail.seesScore(81);
    await roundDetail.tapCancelEdit();
    await roundDetail.seesViewActions();
    await roundDetail.seesScore(78);
  });
});

test("leaving mid-edit asks first, and discarding leaves the round as it was", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(1, 7);
  await roundDetail.leaveTo("Dashboard");
  await roundDetail.seesLeavePrompt();
  await roundDetail.staysAt(`/rounds/${halfMoonBayRound.id}`);

  await roundDetail.discardAndLeave();
  await roundDetail.isAt("/");

  await roundDetail.goBack();
  await roundDetail.seesViewActions();
  await roundDetail.seesScore(78);
});

test("saving from the leave prompt keeps the edit and leaves", async ({ roundDetail }) => {
  await roundDetail.open(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(1, 7);
  await roundDetail.leaveTo("Dashboard");
  await roundDetail.saveAndLeave();
  await roundDetail.isAt("/");

  await roundDetail.goBack();
  await roundDetail.seesViewActions();
  await roundDetail.seesScore(80);
});

test("the Rounds button asks first mid-edit, and Keep editing stays with the edit", async ({ roundDetail }) => {
  await roundDetail.openFromRounds(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(1, 7);
  await roundDetail.tapBack();
  await roundDetail.seesLeavePrompt();

  await roundDetail.keepEditing();
  await roundDetail.isAt(`/rounds/${halfMoonBayRound.id}`);
  await roundDetail.seesEditing();
  await roundDetail.seesScore(80);
});

test("the Rounds button goes straight back when the edit changed nothing", async ({ roundDetail }) => {
  await roundDetail.openFromRounds(halfMoonBayRound, { fullCourses: [halfMoonBayCourse] });
  await roundDetail.tapEdit();
  await roundDetail.typeStrokes(10, 7);
  await roundDetail.typeStrokes(10, 4);
  await roundDetail.tapBack();
  await roundDetail.isAt("/rounds");
});
