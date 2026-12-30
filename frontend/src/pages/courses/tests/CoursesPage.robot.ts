import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../testing/playwright";
import type { CourseSummaryDto } from "../../../types/api";
import { FakeSession } from "../../../testing/fakes/FakeSession";
import type { FakeBackendSeed } from "../../../testing/fakes/FakeBackend";
import { switchToDark } from "../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../testing/fullPageCapture";

export class CoursesRobot {
  private readonly page: Page;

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
    courses: CourseSummaryDto[],
    seed: Omit<FakeBackendSeed, "courses"> = {},
  ): Promise<this> {
    await FakeSession.install(this.page, { courses, ...seed });
    await this.page.goto("/courses");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByPlaceholder("Search courses")).toBeVisible();
    return this;
  }

  async openFailed(): Promise<this> {
    await FakeSession.install(this.page, { coursesError: "Could not load courses." });
    await this.page.goto("/courses");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("alert")).toBeVisible();
    return this;
  }

  async search(query: string): Promise<this> {
    await this.page.getByPlaceholder("Search courses").fill(query);
    return this;
  }

  async tapCourse(name: string): Promise<this> {
    await this.page.getByRole("button", { name, exact: true }).click();
    return this;
  }

  async isAtCourse(id: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`/courses/${id}`));
    await expect(this.page.getByRole("button", { name: "Courses", exact: true })).toBeVisible();
    return this;
  }

  async goBack(): Promise<this> {
    await this.page.getByRole("button", { name: "Courses", exact: true }).click();
    await expect(this.page.getByPlaceholder("Search courses")).toBeVisible();
    return this;
  }

  async seesFetched(...paths: string[]): Promise<this> {
    const fetched = () => performance.getEntriesByType("resource").map(({ name }) => new URL(name).pathname);
    await expect.poll(() => this.page.evaluate(fetched)).toEqual(expect.arrayContaining(paths));
    return this;
  }

  async seesCourse(name: string): Promise<this> {
    await expect(this.page.getByText(name).first()).toBeVisible();
    return this;
  }

  async seesDetail(name: string): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Courses", exact: true })).toBeVisible();
    await expect(this.page.getByRole("heading", { name })).toBeVisible();
    return this;
  }

  private row(name: string) {
    return this.page.locator("[data-slot=course-preview]").filter({ hasText: name });
  }

  async seesRecord(name: string, record: string): Promise<this> {
    await expect(this.row(name)).toContainText(record);
    return this;
  }

  async sortBy(label: string): Promise<this> {
    await this.openSortMenu();
    await this.page
      .getByRole("menuitemradio", { name: label, exact: true })
      .or(this.page.locator("[data-slot=sheet-option]").getByText(label, { exact: true }))
      .click();
    return this;
  }

  async openSortMenu(): Promise<this> {
    await this.page.getByRole("button", { name: /^Sort by(: .+)?$/ }).click();
    return this;
  }

  async seesSortMenu(): Promise<this> {
    await expect(this.page.locator("[data-slot=picker-options]")).toBeVisible();
    return this;
  }

  async seesFirstCourse(name: string): Promise<this> {
    await expect(this.page.locator("[data-slot=course-preview]").first()).toContainText(name);
    return this;
  }

  async seesBadge(name: string, label: string): Promise<this> {
    await expect(this.row(name).getByRole("button", { name: label, exact: true })).toBeVisible();
    return this;
  }

  async tapBadge(name: string, label: string): Promise<this> {
    await this.row(name).getByRole("button", { name: label, exact: true }).click();
    return this;
  }

  async seesBadgeNote(note: string): Promise<this> {
    await expect(this.page.locator("[data-slot=record-badge-detail]")).toContainText(note);
    return this;
  }

  async doesNotSeeCourse(name: string): Promise<this> {
    await expect(this.page.getByText(name)).toHaveCount(0);
    return this;
  }

  async seesEmptyState(): Promise<this> {
    await expect(this.page.getByText("No courses found.")).toBeVisible();
    return this;
  }

  async doesNotSeeEmptyState(): Promise<this> {
    await expect(this.page.getByText("No courses found.")).toHaveCount(0);
    return this;
  }

  async capture(name: string): Promise<this> {
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, captureOptions());
    return this;
  }
}

export const test = base.extend<{ courses: CoursesRobot }>({
  courses: async ({ page }, provide) => {
    await provide(new CoursesRobot(page));
  },
});
