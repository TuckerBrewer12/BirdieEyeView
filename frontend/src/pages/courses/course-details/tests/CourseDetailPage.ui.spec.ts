import { test } from "./CourseDetailPage.robot";
import { populatedCourses } from "../../../../testing/fixtures/courses";
import { halfMoonBayAnalytics } from "../../../../testing/fixtures/courseAnalytics";
import { halfMoonBayCourse, muniNineCourse } from "../../../../testing/fixtures/roundDetails";
import { storedRounds } from "../../../../testing/fixtures/rounds";

test("opening a course URL and back returns to the list", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, { courses: populatedCourses });
  await courseDetail.isAtCourse("course-hmb");
  await courseDetail.goBack();
  await courseDetail.isAtCourses();
});

test("the scorecard reads off the longest tee until another is picked", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse);
  await courseDetail.seesSelectedTee("Blue");
  await courseDetail.seesTeeLine("Blue tees · 6,500 yds · 72.4 / 130");
  await courseDetail.tapTee("White");
  await courseDetail.seesSelectedTee("White");
  await courseDetail.seesTeeLine("White tees · 6,100 yds · 70.1 / 122");
});

test("a course played shows the golfer's average row and record", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, { courseAnalytics: halfMoonBayAnalytics });
  await courseDetail.seesAverageRow();
  await courseDetail.seesRecord("75.0");
});

test("a course not played offers to scan a round there, with the course picked ahead", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse);
  await courseDetail.seesNotPlayed();
  await courseDetail.tapScanARound();
  await courseDetail.isAtScan();
  await courseDetail.seesScanAt("Half Moon Bay");
});

test("a record that didn't load says so, and Retry shows it", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, {
    courseAnalytics: halfMoonBayAnalytics,
    courseAnalyticsError: "Stats are down.",
  });
  await courseDetail.seesRecordError();
  courseDetail.recordRecovers();
  await courseDetail.retryRecord();
  await courseDetail.seesRecord("75.0");
});

test("tapping a recent round opens its detail", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, {
    courseAnalytics: halfMoonBayAnalytics,
    rounds: storedRounds,
  });
  await courseDetail.tapRecentRound("Jun 15, 2026");
  await courseDetail.isAtRound("round-1");
});

test("the best round in the record opens that round", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, { courseAnalytics: halfMoonBayAnalytics, rounds: storedRounds });
  await courseDetail.tapRecord("Best");
  await courseDetail.isAtRound("round-2");
});

test("my performance shows the trend and the hole charts, and orders the holes hardest first", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, { courseAnalytics: halfMoonBayAnalytics });
  await courseDetail.tapView("My performance");
  await courseDetail.seesPerformance();
  await courseDetail.tapHoleOrder("Hardest first");
  await courseDetail.seesHolesHardestFirst();
  await courseDetail.tapView("Course");
  await courseDetail.seesAverageRow();
});

test("hovering a hole in greens and putts shows its GIR and putts", async ({ courseDetail }) => {
  await courseDetail.open(halfMoonBayCourse, { courseAnalytics: halfMoonBayAnalytics });
  await courseDetail.tapView("My performance");
  await courseDetail.seesPerformance();
  await courseDetail.hoverGreensAndPuttsHole(3);
  await courseDetail.seesGreensAndPuttsHoverCard(["Hole 3", "GIR 50%", "Putts 2.0"]);
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("an 18-hole course stacks both nines, and a 9-hole course shows one", async ({ courseDetail }) => {
    await courseDetail.open(halfMoonBayCourse);
    await courseDetail.seesScorecardNines(2);
    await courseDetail.open(muniNineCourse);
    await courseDetail.seesScorecardNines(1);
  });
});

test("a 9-hole course has no back nine or 18-hole total on a wide screen", async ({ courseDetail }) => {
  await courseDetail.open(muniNineCourse);
  await courseDetail.seesHoleRow([1, 2, 3, 4, 5, 6, 7, 8, 9, "Out"]);
});
