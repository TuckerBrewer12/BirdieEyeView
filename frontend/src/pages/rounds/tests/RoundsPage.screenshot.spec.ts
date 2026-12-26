import { test } from "./RoundsPage.robot";
import { searchableCourses } from "../../../testing/fixtures/courses";
import { recordRounds, storedNines, storedRounds } from "../../../testing/fixtures/rounds";

test("populated list, light and dark", async ({ rounds }) => {
  await rounds.open(storedRounds);
  await rounds.seesCourse("Half Moon Bay");
  await rounds.capture("rounds-populated.png");
  await rounds.switchToDark();
  await rounds.capture("rounds-populated-dark.png");
});

test("a record badge's note open", async ({ rounds }) => {
  await rounds.open(recordRounds);
  await rounds.tapBadge("Blue Rock", "Lowest score");
  await rounds.seesBadgeNote("69 is your best round.");
  await rounds.capture("rounds-badge-note.png");
});

test("empty list", async ({ rounds }) => {
  await rounds.open([]);
  await rounds.seesEmptyState();
  await rounds.capture("rounds-empty.png");
});

test("failed load", async ({ rounds }) => {
  await rounds.openFailing(storedRounds);
  await rounds.seesLoadError();
  await rounds.capture("rounds-load-error.png");
});

test("course link panel open", async ({ rounds }) => {
  await rounds.open(storedRounds);
  await rounds.openLinkFor("Scanned Scorecard");
  await rounds.seesLinkPanel();
  await rounds.capture("rounds-link-open.png");
});

test("course link failed", async ({ rounds }) => {
  await rounds.open(storedRounds, { courses: searchableCourses, linkError: "That course is not available." });
  await rounds.openLinkFor("Scanned Scorecard");
  await rounds.searchCourses("Pebble");
  await rounds.pickCourse("Pebble Beach");
  await rounds.seesLinkError("That course is not available.");
  await rounds.seesLinkPanel();
  await rounds.capture("rounds-link-error.png");
});

test("sort menu open", async ({ rounds }) => {
  await rounds.open(storedRounds);
  await rounds.openSortMenu();
  await rounds.seesSortMenu();
  await rounds.capture("rounds-sort-open.png", { fullPage: false });
});

test("nines with the holes switch, light and dark", async ({ rounds }) => {
  await rounds.open([...storedRounds, ...storedNines]);
  await rounds.seesNineHolesTags(2);
  await rounds.capture("rounds-nines.png");
  await rounds.switchToDark();
  await rounds.capture("rounds-nines-dark.png");
});

test("9 holes picked", async ({ rounds }) => {
  await rounds.open([...storedRounds, ...storedNines]);
  await rounds.tapHoles("9 holes");
  await rounds.seesRoundCount(2);
  await rounds.capture("rounds-nines-only.png");
});
