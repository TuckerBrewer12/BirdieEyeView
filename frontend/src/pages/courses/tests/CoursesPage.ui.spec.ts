import { test } from "./CoursesPage.robot";
import { populatedCourses } from "../../../testing/fixtures/courses";
import { TEST_USER } from "../../../testing/fakes/FakeBackend";
import { halfMoonBayCourse } from "../../../testing/fixtures/roundDetails";
import { recordRounds, storedRounds } from "../../../testing/fixtures/rounds";

test("search keeps matching courses and hides the rest", async ({ courses }) => {
  await courses.open(populatedCourses);
  await courses.search("Blue");
  await courses.seesCourse("Blue Rock");
  await courses.doesNotSeeCourse("Half Moon Bay");
});

test("each course carries the golfer's record there, searched or not", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: storedRounds });
  await courses.seesRecord("Half Moon Bay", "75.0");
  await courses.seesRecord("Pebble Beach", "Not played");
  await courses.search("Half");
  await courses.seesRecord("Half Moon Bay", "75.0");
});

test("tapping a course opens its page and back returns to the list", async ({ courses }) => {
  await courses.open(populatedCourses, { fullCourses: [halfMoonBayCourse] });
  await courses.tapCourse("Half Moon Bay");
  await courses.isAtCourse("course-hmb");
  await courses.seesDetail("Half Moon Bay");
  await courses.goBack();
  await courses.seesCourse("Blue Rock");
});

test("a course and its record are fetched while its row is on screen, before it is opened", async ({ courses }) => {
  await courses.open(populatedCourses, { fullCourses: [halfMoonBayCourse] });
  await courses.seesFetched("/api/courses/course-hmb", `/api/stats/course-analytics/${TEST_USER.user_id}/course-hmb`);
});

test("picking a sort reorders the list", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: storedRounds });
  await courses.seesFirstCourse("Blue Rock");
  await courses.sortBy("Most played");
  await courses.seesFirstCourse("Half Moon Bay");
});

test("the most played course carries a badge that says so", async ({ courses }) => {
  await courses.open(populatedCourses, { rounds: recordRounds });
  await courses.tapBadge("Half Moon Bay", "Most played");
  await courses.seesBadgeNote("Your most played course: 2 rounds.");
});
