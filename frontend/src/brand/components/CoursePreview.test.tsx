import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { courseSummaryFrom, type CourseSummary } from "@/domain/course";
import { populatedCourses } from "@/testing/fixtures/courses";
import { CoursePreview } from "./CoursePreview";

const [halfMoonBay, , pebbleBeach] = populatedCourses.map(courseSummaryFrom);

function playedOn(course: CourseSummary, lastPlayed: string | null): CourseSummary {
  return { ...course, record: course.record && { ...course.record, lastPlayed } };
}

describe("CoursePreview", () => {
  it("opens the course from its name", () => {
    let opened = 0;
    render(<CoursePreview course={halfMoonBay} onClick={() => void opened++} />);
    fireEvent.click(screen.getByRole("button", { name: "Half Moon Bay" }));
    expect(opened).toBe(1);
  });

  it("says when the course was last played once the list knows it", () => {
    render(<CoursePreview course={playedOn(halfMoonBay, "2026-06-15")} />);
    expect(screen.getByText("Last played Jun 15")).toBeInTheDocument();
  });

  it("leaves the last played line out while the list doesn't send the day", () => {
    render(<CoursePreview course={playedOn(halfMoonBay, null)} />);
    expect(screen.queryByText(/Last played/)).toBeNull();
  });

  it("says a course hasn't been played yet", () => {
    render(<CoursePreview course={pebbleBeach} />);
    expect(screen.getAllByText("Not played yet").length).toBeGreaterThan(0);
  });

  it("carries the Most played badge, whose note opens without opening the course", async () => {
    let opened = 0;
    render(
      <CoursePreview
        course={halfMoonBay}
        records={[{ kind: "most-played", value: 2 }]}
        onClick={() => void opened++}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Most played" }));
    expect(await screen.findByText("Your most played course: 2 rounds.")).toBeInTheDocument();
    expect(opened).toBe(0);
  });
});
