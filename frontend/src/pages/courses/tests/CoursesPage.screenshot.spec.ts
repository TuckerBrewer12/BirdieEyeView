import { test } from "./CoursesPage.robot";
import { populatedCourses } from "../../../testing/fixtures/courses";
import { recordRounds } from "../../../testing/fixtures/rounds";

test("populated list, light and dark", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: recordRounds });
  await courses.seesRecord("Half Moon Bay", "75.0");
  await courses.seesBadge("Half Moon Bay", "Most played");
  await courses.capture("courses-populated.png");
  await courses.switchToDark();
  await courses.capture("courses-populated-dark.png");
});

test("sort menu open", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: recordRounds });
  await courses.openSortMenu();
  await courses.seesSortMenu();
  await courses.capture("courses-sort-menu.png");
});

test("most played note open", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: recordRounds });
  await courses.tapBadge("Half Moon Bay", "Most played");
  await courses.seesBadgeNote("Your most played course: 2 rounds.");
  await courses.capture("courses-most-played-note.png");
});

test("empty list", async ({ courses }) => {
  await courses.open([]);
  await courses.seesEmptyState();
  await courses.capture("courses-empty.png");
});

test("load error does not show empty copy", async ({ courses }) => {
  await courses.openFailed();
  await courses.doesNotSeeEmptyState();
  await courses.capture("courses-error.png");
});
