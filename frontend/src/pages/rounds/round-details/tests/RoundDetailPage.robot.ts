import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../../testing/playwright";
import type { RoundDto } from "../../../../types/api";
import { FakeSession } from "../../../../testing/fakes/FakeSession";
import type { FakeBackend, FakeBackendSeed } from "../../../../testing/fakes/FakeBackend";
import { formatCourseName } from "../../../../domain/course";
import { switchToDark } from "../../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../../testing/fullPageCapture";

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

  async changeStrokes(hole: number, strokes: number): Promise<this> {
    const box = this.page.getByLabel(`Hole ${hole} strokes`);
    if (await box.isVisible()) return this.typeStrokes(hole, strokes);
    await this.page.getByRole("button", { name: new RegExp(`^Hole ${hole}, `) }).click();
    await this.pickInHole("Score", String(strokes));
    return this.tapDone();
  }

  async clearStrokes(hole: number): Promise<this> {
    await this.page.getByLabel(`Hole ${hole} strokes`).fill("");
    return this;
  }

  async typePutts(hole: number, putts: number): Promise<this> {
    await this.page.getByLabel(`Hole ${hole} putts`).fill(String(putts));
    return this;
  }

  async tapGreen(hole: number): Promise<this> {
    await this.page.getByRole("button", { name: new RegExp(`^Hole ${hole} green: `) }).click();
    return this;
  }

  async seesGreen(hole: number, word: "hit" | "missed" | "not recorded"): Promise<this> {
    await expect(this.page.getByRole("button", { name: `Hole ${hole} green: ${word}`, exact: true })).toBeVisible();
    return this;
  }

  async seesHandicapAfter(index: string): Promise<this> {
    const card = this.page.locator('[data-slot="round-handicap"]');
    await expect(card.getByText("Handicap after this round")).toBeVisible();
    await expect(card).toContainText(index);
    return this;
  }

  async seesNoHandicapAfter(): Promise<this> {
    await expect(this.page.locator('[data-slot="round-handicap"]')).toHaveCount(0);
    return this;
  }

  private holePicker() {
    return this.page.getByRole("dialog");
  }

  async tapHole(label: string): Promise<this> {
    await this.page.getByRole("button", { name: label, exact: true }).click();
    return this;
  }

  async seesHolePicker(hole: number, facts: string): Promise<this> {
    const picker = this.holePicker();
    await expect(picker.getByRole("heading", { name: `Hole ${hole}`, exact: true })).toBeVisible();
    await expect(picker.getByText(facts, { exact: true })).toBeVisible();
    await expect(picker).toContainText("Score");
    return this;
  }

  async focusIsInHolePicker(): Promise<this> {
    await expect.poll(() => this.holePicker().evaluate((dialog) => dialog.contains(document.activeElement))).toBe(true);
    return this;
  }

  async pickInHole(group: "Score" | "Putts", value: string): Promise<this> {
    await this.holePicker().getByRole("group", { name: group, exact: true }).getByRole("button", { name: value, exact: true }).click();
    return this;
  }

  async seesPickedInHole(group: "Score" | "Putts", value: string): Promise<this> {
    const button = this.holePicker().getByRole("group", { name: group, exact: true }).getByRole("button", { name: value, exact: true });
    await expect(button).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesNothingPickedInHole(group: "Score" | "Putts"): Promise<this> {
    await expect(
      this.holePicker().getByRole("group", { name: group, exact: true }).locator('[aria-pressed="true"]'),
    ).toHaveCount(0);
    return this;
  }

  async typeInHole(field: string, value: string): Promise<this> {
    await this.holePicker().getByRole("textbox", { name: field }).fill(value);
    return this;
  }

  private greenChoices() {
    return this.holePicker().getByRole("group", { name: "Green in regulation", exact: true });
  }

  async pickGreenInHole(choice: "Hit" | "Missed"): Promise<this> {
    await this.greenChoices().getByRole("button", { name: choice, exact: true }).click();
    return this;
  }

  async seesGreenInHole(choice: "Hit" | "Missed" | null): Promise<this> {
    for (const each of ["Hit", "Missed"] as const) {
      await expect(this.greenChoices().getByRole("button", { name: each, exact: true })).toHaveAttribute(
        "aria-pressed",
        String(each === choice),
      );
    }
    return this;
  }

  async seesHitDisabled(): Promise<this> {
    await expect(this.holePicker().getByRole("button", { name: "Hit", exact: true })).toBeDisabled();
    return this;
  }

  async stepToHole(hole: number): Promise<this> {
    await this.holePicker().getByRole("button", { name: `Hole ${hole}`, exact: true }).click();
    await expect(this.holePicker().getByRole("heading", { name: `Hole ${hole}`, exact: true })).toBeVisible();
    return this;
  }

  async tapDone(): Promise<this> {
    await this.holePicker().getByRole("button", { name: "Done", exact: true }).click();
    await expect(this.holePicker()).toHaveCount(0);
    return this;
  }

  async seesFocusOnHole(label: string): Promise<this> {
    await expect(this.page.getByRole("button", { name: label, exact: true })).toBeFocused();
    return this;
  }

  async tapSave(): Promise<this> {
    await this.page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(this.page.getByRole("button", { name: "Edit", exact: true })).toBeVisible();
    return this;
  }

  async seesScore(score: number): Promise<this> {
    const summary = this.page.locator('[data-slot="round-summary"]:visible, [data-slot="round-edit-score"]:visible');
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

  async seesComparison(
    window: string,
    score: { title: string; average: string; gap: string },
    row: { label: string; average: string; difference: string },
  ): Promise<this> {
    const card = this.page.locator('[data-slot="round-comparison"]');
    await expect(card.getByRole("heading", { name: score.title })).toBeVisible();
    await expect(card.getByRole("button", { name: window, exact: true })).toHaveAttribute("aria-pressed", "true");
    const headline = card.locator('[data-slot="comparison-headline"]');
    await expect(headline).toContainText(`vs ${score.average}`);
    await expect(headline).toContainText(score.gap);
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
