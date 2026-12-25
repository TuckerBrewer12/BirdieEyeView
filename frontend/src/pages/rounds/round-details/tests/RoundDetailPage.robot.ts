import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../../testing/playwright";
import type { RoundDto } from "../../../../types/api";
import { FakeSession } from "../../../../testing/fakes/FakeSession";
import type { FakeBackend, FakeBackendSeed } from "../../../../testing/fakes/FakeBackend";
import { formatCourseName } from "../../../../domain/course";
import { switchToDark } from "../../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../../testing/fullPageCapture";

interface SharedPicture {
  lineDrawn: boolean;
  copied: string[];
  fontRequests: string[];
}

export class RoundDetailRobot {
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
    round: RoundDto,
    seed: Omit<FakeBackendSeed, "detailRounds"> = {},
  ): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await FakeSession.install(this.page, { detailRounds: [round], ...seed });
    await this.page.goto(`/rounds/${round.id}`);
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("button", { name: "Rounds" })).toBeVisible();
    const name = formatCourseName(round.course_name_played ?? round.course?.name);
    await expect(this.page.getByText(name).first()).toBeVisible();
    return this;
  }

  async openFromRounds(round: RoundDto, seed: Omit<FakeBackendSeed, "detailRounds"> = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await FakeSession.install(this.page, { detailRounds: [round], ...seed });
    await this.page.goto("/rounds");
    await this.page.goto(`/rounds/${round.id}`);
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("button", { name: "Rounds" })).toBeVisible();
    return this;
  }

  async openFailing(
    round: RoundDto,
    seed: Omit<FakeBackendSeed, "detailRounds"> = {},
    path = `/rounds/${round.id}`,
  ): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    this.backend = await FakeSession.install(this.page, { detailRounds: [round], ...seed });
    await this.page.goto(path);
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("button", { name: "Rounds" })).toBeVisible();
    return this;
  }

  loadRecovers(): this {
    if (this.backend) this.backend.store.roundError = null;
    return this;
  }

  async seesLoadError(message: string): Promise<this> {
    await expect(this.page.getByRole("heading", { name: "Round", exact: true })).toBeVisible();
    await expect(this.page.getByRole("alert").filter({ hasText: message })).toBeVisible();
    return this;
  }

  async seesRetry(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Retry" })).toBeEnabled();
    return this;
  }

  async seesNoRetry(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Rounds" })).toBeVisible();
    await expect(this.page.getByRole("button", { name: /^Retry/ })).toHaveCount(0);
    return this;
  }

  async retry(): Promise<this> {
    await this.page.getByRole("button", { name: "Retry" }).click();
    return this;
  }

  async tapBack(): Promise<this> {
    await this.page.getByRole("button", { name: "Rounds" }).click();
    return this;
  }

  async tapEdit(): Promise<this> {
    await this.page.getByRole("button", { name: "Edit", exact: true }).click();
    await this.seesEditing();
    return this;
  }

  async seesEditing(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Save", exact: true })).toBeVisible();
    return this;
  }

  async tapCancelEdit(): Promise<this> {
    await this.page.getByRole("button", { name: "Cancel" }).click();
    return this;
  }

  async seesViewActions(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Edit", exact: true })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Save", exact: true })).toHaveCount(0);
    return this;
  }

  async typeStrokes(hole: number, strokes: number): Promise<this> {
    await this.page.getByLabel(`Hole ${hole} strokes`).fill(String(strokes));
    return this;
  }

  async clearStrokes(hole: number): Promise<this> {
    await this.page.getByLabel(`Hole ${hole} strokes`).fill("");
    return this;
  }

  async tapSave(): Promise<this> {
    await this.page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(this.page.getByRole("button", { name: "Edit", exact: true })).toBeVisible();
    return this;
  }

  async seesScore(score: number): Promise<this> {
    const summary = this.page.locator('[data-slot="round-summary"]');
    await expect(summary.getByText(String(score), { exact: true }).first()).toBeVisible();
    return this;
  }

  async seesNet(net: number, courseHandicap: number): Promise<this> {
    const summary = this.page.locator('[data-slot="round-summary"]');
    await expect(summary.getByText(`Net · hcp ${courseHandicap}`, { exact: true }).locator("..")).toContainText(String(net));
    return this;
  }

  async seesNoNet(): Promise<this> {
    const summary = this.page.locator('[data-slot="round-summary"]');
    await expect(summary.getByText("Net", { exact: true }).locator("..")).toContainText("—");
    return this;
  }

  async tapTee(color: string): Promise<this> {
    await this.page.getByRole("group", { name: "Tee" }).getByRole("button", { name: new RegExp(`^${color}`, "i") }).click();
    return this;
  }

  async seesTeeField(): Promise<this> {
    await expect(this.page.getByRole("textbox", { name: "Tee" })).toBeVisible();
    return this;
  }

  async typeTee(tee: string): Promise<this> {
    await this.page.getByRole("textbox", { name: "Tee" }).fill(tee);
    return this;
  }

  async seesTee(tee: string): Promise<this> {
    await expect(this.page.locator('[data-slot="round-title"]')).toContainText(`${tee} tees`);
    return this;
  }

  async tapDelete(): Promise<this> {
    await this.page.getByRole("button", { name: "More actions" }).click();
    await this.page.getByRole("menuitem", { name: "Delete round" }).click();
    return this;
  }

  async seesDeleteConfirm(): Promise<this> {
    const dialog = this.page.getByRole("alertdialog");
    await expect(dialog.getByText("Delete this round?")).toBeVisible();
    await expect(dialog.getByText(/Your stats and handicap will update/)).toBeVisible();
    return this;
  }

  async cancelDelete(): Promise<this> {
    await this.page.getByRole("button", { name: "Cancel" }).click();
    await expect(this.page.getByText("Delete this round?")).toHaveCount(0);
    return this;
  }

  async confirmDelete(): Promise<this> {
    await this.page.getByRole("button", { name: "Delete round" }).click();
    return this;
  }

  async tapLinkCourse(): Promise<this> {
    await this.page.getByRole("button", { name: "More actions" }).click();
    await this.page.getByRole("menuitem", { name: "Link to a course" }).click();
    return this;
  }

  async seesLinkPanel(): Promise<this> {
    await expect(this.page.getByText("Link to a course", { exact: true })).toBeVisible();
    await expect(this.page.getByPlaceholder("Search courses…")).toBeVisible();
    return this;
  }

  async seesLinkError(message: string): Promise<this> {
    await expect(this.page.getByRole("alert").filter({ hasText: message })).toBeVisible();
    return this;
  }

  async searchCourses(query: string): Promise<this> {
    await this.page.getByPlaceholder("Search courses…").fill(query);
    return this;
  }

  async pickCourse(name: string): Promise<this> {
    await this.page.getByRole("option", { name: new RegExp(name) }).click();
    return this;
  }

  async seesCourseSearchField(): Promise<this> {
    await expect(this.page.getByPlaceholder("Search courses…")).toBeVisible();
    return this;
  }

  async saveAsCustomName(name: string): Promise<this> {
    await this.page.getByRole("button", { name: `Save as “${name}”` }).click();
    return this;
  }

  async seesCustomNameCard(name: string): Promise<this> {
    await expect(this.page.getByText(name).first()).toBeVisible();
    await expect(this.page.getByText("Custom name · not linked to a course")).toBeVisible();
    await expect(this.page.getByPlaceholder("Search courses…")).toHaveCount(0);
    return this;
  }

  async seesLinkedCard(name: string): Promise<this> {
    await expect(this.page.getByText("Linked", { exact: true })).toBeVisible();
    await expect(this.page.getByText(name).first()).toBeVisible();
    await expect(this.page.getByPlaceholder("Search courses…")).toHaveCount(0);
    return this;
  }

  async tapChangeCourse(): Promise<this> {
    await this.page.getByRole("button", { name: "Change course" }).click();
    return this;
  }

  async tapKeepPlayedName(name: string): Promise<this> {
    await this.page.getByRole("button", { name: `Keep "${name}" without linking` }).click();
    return this;
  }

  async tapEditCourseName(): Promise<this> {
    await this.page.getByRole("button", { name: "Link course" }).click();
    return this;
  }

  async seesCourse(name: string): Promise<this> {
    await expect(this.page.getByText(name).first()).toBeVisible();
    return this;
  }

  async doesNotSeeLinkCourse(): Promise<this> {
    await this.page.getByRole("button", { name: "More actions" }).click();
    await expect(this.page.getByRole("menuitem", { name: "Delete round" })).toBeVisible();
    await expect(this.page.getByRole("menuitem", { name: "Link to a course" })).toHaveCount(0);
    await this.page.keyboard.press("Escape");
    return this;
  }

  private leavePrompt() {
    return this.page.getByRole("alertdialog", { name: "Save changes before leaving?" });
  }

  async leaveTo(label: string): Promise<this> {
    await this.page.getByRole("link", { name: label, exact: true }).locator("visible=true").first().click();
    return this;
  }

  async seesLeavePrompt(): Promise<this> {
    await expect(this.leavePrompt()).toBeVisible();
    return this;
  }

  async saveAndLeave(): Promise<this> {
    await this.leavePrompt().getByRole("button", { name: "Save", exact: true }).click();
    return this;
  }

  async discardAndLeave(): Promise<this> {
    await this.leavePrompt().getByRole("button", { name: "Discard", exact: true }).click();
    return this;
  }

  async keepEditing(): Promise<this> {
    await this.leavePrompt().getByRole("button", { name: "Keep editing" }).click();
    await expect(this.leavePrompt()).toHaveCount(0);
    return this;
  }

  async goBack(): Promise<this> {
    await this.page.goBack();
    await expect(this.page.getByRole("button", { name: "Rounds" })).toBeVisible();
    return this;
  }

  async isAt(path: string): Promise<this> {
    await expect(this.leavePrompt()).toHaveCount(0);
    await expect.poll(() => new URL(this.page.url()).pathname).toBe(path);
    return this;
  }

  async staysAt(path: string): Promise<this> {
    await expect.poll(() => new URL(this.page.url()).pathname).toBe(path);
    return this;
  }

  async isAtRounds(): Promise<this> {
    await expect(this.page).toHaveURL(/\/rounds$/);
    return this;
  }

  async seesComparison(window: string, row: { label: string; average: string; difference: string }): Promise<this> {
    const card = this.page.locator('[data-slot="round-comparison"]');
    await expect(card.getByText("vs your average")).toBeVisible();
    await expect(card.getByRole("button", { name: window, exact: true })).toHaveAttribute("aria-pressed", "true");
    const line = card.getByText(row.label, { exact: true }).locator("..");
    await expect(line).toContainText(row.average);
    await expect(line).toContainText(row.difference);
    return this;
  }

  async tapComparisonWindow(window: string): Promise<this> {
    await this.page.locator('[data-slot="round-comparison"]').getByRole("button", { name: window, exact: true }).click();
    return this;
  }

  async seesNoComparisonYet(): Promise<this> {
    await expect(this.page.getByText("No earlier rounds to compare with yet.")).toBeVisible();
    return this;
  }

  async sharesPicture(): Promise<SharedPicture> {
    const fontRequests: string[] = [];
    await this.page.evaluate(() => {
      const setProperty = CSSStyleDeclaration.prototype.setProperty;
      const copied = new Set<string>();
      CSSStyleDeclaration.prototype.setProperty = function (name, ...rest) {
        copied.add(name);
        setProperty.call(this, name, ...rest);
      };
      navigator.canShare = () => true;
      navigator.share = async (data) => {
        const image = await createImageBitmap(data!.files![0]);
        const canvas = document.createElement("canvas");
        canvas.width = image.width;
        canvas.height = image.height;
        const context = canvas.getContext("2d")!;
        context.drawImage(image, 0, 0);
        const card = document.querySelector('[data-slot="round-share-card"]')!;
        const origin = card.getBoundingClientRect();
        const chart = card.querySelector('[data-slot="running-to-par-line"] svg')!.getBoundingClientRect();
        const pixels = context.getImageData(
          (chart.x - origin.x) * 2,
          (chart.y - origin.y) * 2,
          chart.width * 2,
          chart.height * 2,
        ).data;
        const colors = new Set<string>();
        for (let i = 0; i < pixels.length; i += 4) colors.add(pixels.slice(i, i + 4).join());
        context.fillStyle = getComputedStyle(card.querySelector('[data-slot="running-to-par-line"] path')!).stroke;
        context.fillRect(0, 0, 1, 1);
        const line = context.getImageData(0, 0, 1, 1).data.join();
        Object.assign(window, { shared: { lineDrawn: colors.has(line), copied: [...copied] } });
      };
    });
    this.page.on("request", (request) => {
      if (request.url().includes(".woff2")) fontRequests.push(request.url());
    });
    await this.page.getByRole("button", { name: "Share", exact: true }).click();
    await this.page.waitForFunction(() => "shared" in window);
    const shared = await this.page.evaluate(
      () => (window as unknown as { shared: Omit<SharedPicture, "fontRequests"> }).shared,
    );
    return { ...shared, fontRequests };
  }

  async capture(name: string, options: { fullPage?: boolean } = {}): Promise<this> {
    if (await this.page.locator('[data-slot="round-flow"]').isVisible()) {
      await expect(this.page.locator("svg circle").last()).toBeVisible();
    }
    await readyForCapture(this.page, options.fullPage);
    await expect(this.page).toHaveScreenshot(name, captureOptions(options.fullPage));
    return this;
  }
}

export const test = base.extend<{ roundDetail: RoundDetailRobot }>({
  roundDetail: async ({ page }, provide) => {
    await provide(new RoundDetailRobot(page));
  },
});
