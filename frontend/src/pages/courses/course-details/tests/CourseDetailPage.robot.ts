import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../../testing/playwright";
import type { CourseDto } from "../../../../types/api";
import { FakeSession } from "../../../../testing/fakes/FakeSession";
import type { FakeBackend, FakeBackendSeed } from "../../../../testing/fakes/FakeBackend";
import { switchToDark } from "../../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../../testing/fullPageCapture";

export class CourseDetailRobot {
  private readonly page: Page;
  private backend: FakeBackend | null = null;

  constructor(page: Page) {
    this.page = page;
  }

  async dark(): Promise<this> {
    await this.page.addInitScript(() => {
      localStorage.setItem("theme", "dark");
    });
    return this;
  }

  async switchToDark(): Promise<this> {
    await switchToDark(this.page);
    return this;
  }

  async open(
    course: CourseDto,
    seed: Omit<FakeBackendSeed, "fullCourses"> = {},
  ): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    this.backend = await FakeSession.install(this.page, { fullCourses: [course], ...seed });
    await this.page.goto(`/courses/${course.id}`);
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("button", { name: "Courses", exact: true })).toBeVisible();
    await expect(this.page.getByRole("heading", { name: course.name ?? "" })).toBeVisible();
    return this;
  }

  async seesCourse(name: string): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Courses", exact: true })).toBeVisible();
    await expect(this.page.getByRole("heading", { name })).toBeVisible();
    return this;
  }

  async seesRecord(average: string): Promise<this> {
    const record = this.page.locator("[data-slot=course-record]");
    await expect(record.getByText("Average")).toBeVisible();
    await expect(record.getByText(average, { exact: true })).toBeVisible();
    await expect(this.page.getByRole("heading", { name: "Recent rounds" })).toBeVisible();
    return this;
  }

  async seesAverageRow(): Promise<this> {
    await expect(this.page.getByRole("rowheader", { name: /^Avg$/ }).first()).toBeVisible();
    return this;
  }

  async tapRecord(label: "Best" | "Worst"): Promise<this> {
    await this.page.locator("[data-slot=course-record]").getByRole("button", { name: new RegExp(`^${label}`) }).click();
    return this;
  }

  async tapView(name: "Course" | "My performance"): Promise<this> {
    await this.page.getByRole("group", { name: "View" }).getByRole("button", { name }).click();
    return this;
  }

  async seesPerformance(): Promise<this> {
    await expect(this.page.getByRole("heading", { name: "Score trend" })).toBeVisible();
    await expect(this.page.getByRole("img", { name: "Average to par on each hole" })).toBeVisible();
    await expect(this.page.getByRole("img", { name: "Greens hit and average putts on each hole" })).toBeVisible();
    return this;
  }

  async hoverGreensAndPuttsHole(hole: number): Promise<this> {
    const chart = this.page.getByRole("img", { name: "Greens hit and average putts on each hole" });
    await chart.getByText(String(hole), { exact: true }).last().hover();
    return this;
  }

  async seesGreensAndPuttsHoverCard(lines: readonly string[]): Promise<this> {
    const card = this.page.locator("[data-slot=hole-greens-putts-chart] [data-slot=chart-tooltip]");
    for (const line of lines) await expect(card.getByText(line, { exact: true })).toBeVisible();
    return this;
  }

  async tapHoleOrder(name: "By hole" | "Hardest first"): Promise<this> {
    await this.page.getByRole("group", { name: "Order holes" }).getByRole("button", { name }).click();
    return this;
  }

  async seesHolesHardestFirst(): Promise<this> {
    await expect(this.page.getByRole("img", { name: "Average to par on each hole, hardest first" })).toBeVisible();
    return this;
  }

  async seesRecordError(): Promise<this> {
    await expect(this.page.locator("[data-slot=record-error]")).toBeVisible();
    await expect(this.page.locator("[data-slot=not-played]")).toHaveCount(0);
    return this;
  }

  recordRecovers(): this {
    if (this.backend) this.backend.store.courseAnalyticsError = null;
    return this;
  }

  async retryRecord(): Promise<this> {
    await this.page.locator("[data-slot=record-error]").getByRole("button", { name: "Retry" }).click();
    return this;
  }

  async seesNotPlayed(): Promise<this> {
    await expect(this.page.getByText("You haven’t played here yet.")).toBeVisible();
    await expect(this.page.getByRole("rowheader", { name: /^Avg$/ })).toHaveCount(0);
    return this;
  }

  async tapScanARound(): Promise<this> {
    await this.page.getByRole("button", { name: "Scan a round" }).click();
    return this;
  }

  async isAtScan(): Promise<this> {
    await expect(this.page).toHaveURL(/\/scan$/);
    return this;
  }

  async seesScanAt(courseName: string): Promise<this> {
    await expect(this.page.getByText(courseName, { exact: true })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Clear course" })).toBeVisible();
    return this;
  }

  async tapRecentRound(dateLabel: string): Promise<this> {
    await this.page.getByRole("button", { name: new RegExp(`^${dateLabel}`) }).click();
    return this;
  }

  async seesCourseLine(line: string): Promise<this> {
    await expect(this.page.locator("[data-slot=course-title]")).toContainText(line);
    await expect(this.page.locator("[data-slot=course-title]")).not.toContainText("Par");
    return this;
  }

  async seesMissingNineNote(note: string): Promise<this> {
    await expect(this.page.locator("[data-slot=missing-nine]")).toHaveText(note);
    return this;
  }

  async seesNoMissingNineNote(): Promise<this> {
    await expect(this.page.locator("[data-slot=course-scorecard]")).toBeVisible();
    await expect(this.page.locator("[data-slot=missing-nine]")).toHaveCount(0);
    return this;
  }

  async seesTeeLine(line: string): Promise<this> {
    await expect(this.page.locator("[data-slot=course-scorecard]").getByText(line, { exact: true })).toBeVisible();
    return this;
  }

  async isAtRound(id: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`/rounds/${id}`));
    return this;
  }

  async tapTee(color: string): Promise<this> {
    await this.page.getByRole("group", { name: "Tee" }).getByRole("button", { name: new RegExp(`^${color}\\b`) }).click();
    return this;
  }

  async seesSelectedTee(color: string): Promise<this> {
    await expect(
      this.page.getByRole("group", { name: "Tee" }).getByRole("button", { name: new RegExp(`^${color}\\b`) }),
    ).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async openMissing(): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await FakeSession.install(this.page, {});
    await this.page.goto("/courses/missing");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    return this;
  }

  async seesNotFound(): Promise<this> {
    await expect(this.page.getByRole("alert")).toBeVisible();
    return this;
  }

  async goBack(): Promise<this> {
    await this.page.getByRole("button", { name: "Courses", exact: true }).click();
    await expect(this.page.getByPlaceholder("Search courses")).toBeVisible();
    return this;
  }

  async isAtCourse(id: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`/courses/${id}`));
    await expect(this.page.getByRole("button", { name: "Courses", exact: true })).toBeVisible();
    return this;
  }

  async isAtCourses(): Promise<this> {
    await expect(this.page).toHaveURL(/\/courses$/);
    return this;
  }

  async capture(name: string): Promise<this> {
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, captureOptions());
    return this;
  }
}

export const test = base.extend<{ courseDetail: CourseDetailRobot }>({
  courseDetail: async ({ page }, provide) => {
    await provide(new CourseDetailRobot(page));
  },
});
