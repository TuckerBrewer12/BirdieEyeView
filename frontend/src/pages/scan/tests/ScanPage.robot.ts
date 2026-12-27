import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { type Download, type Page } from "@playwright/test";
import { test as base, expect } from "../../../testing/playwright";
import { FakeSession } from "../../../testing/fakes/FakeSession";
import type { FakeBackend, FakeBackendSeed } from "../../../testing/fakes/FakeBackend";
import type { CourseDto } from "../../../types/api";
import type { PlayedNine } from "../../../domain/round";
import { scannedCard } from "../../../testing/fixtures/scan";
import { cardTextOf } from "../../../testing/fakes/scanResponses";
import { seenInFull } from "../../../testing/seenInFull";
import { switchToDark } from "../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../testing/fullPageCapture";

const NINE_LABELS: Record<PlayedNine, string> = { front: "Front nine", back: "Back nine" };
const CARD_PHOTO = fileURLToPath(new URL("../../../../public/hero/physical-card.jpg", import.meta.url));
const CARD_NAME = "physical-card.jpg";
const OTHER_PICTURE = fileURLToPath(new URL("../../../../public/icon-192.png", import.meta.url));

const cardPhoto = (name: string) => ({ name, mimeType: "image/jpeg", buffer: readFileSync(CARD_PHOTO) });
const ANOTHER_PHOTO = cardPhoto("another-card.jpg");

export const FRONT_SIDE = CARD_NAME;
export const BACK_SIDE = "back-side.jpg";

type PhotoNumber = 1 | 2;

const MAIN_BUTTON = /(^| )bg-primary( |$)/;
const NOT_MAIN_BUTTON = /^(?!.*(?:^| )bg-primary(?: |$))/;

export class ScanRobot {
  private readonly page: Page;
  private backend: FakeBackend | null = null;
  private shared: Download | null = null;

  constructor(page: Page) {
    this.page = page;
  }

  private title() {
    return this.page.locator("[data-slot=page-title]").filter({ hasText: /^Scan$/ });
  }

  private phone() {
    return (this.page.viewportSize()?.width ?? 1280) < 768;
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

  async open(seed: FakeBackendSeed = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await this.page.clock.setFixedTime(new Date("2026-10-15T12:00:00Z"));
    this.backend = await FakeSession.install(this.page, { scan: scannedCard, ...seed });
    await this.page.goto("/scan");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.title()).toBeVisible();
    return this;
  }

  async openFromCourse(course: CourseDto, seed: FakeBackendSeed = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await this.page.clock.setFixedTime(new Date("2026-10-15T12:00:00Z"));
    this.backend = await FakeSession.install(this.page, { scan: scannedCard, fullCourses: [course], ...seed });
    await this.page.goto(`/courses/${course.id}`);
    await this.page.getByRole("button", { name: "Scan a round" }).click();
    await expect(this.title()).toBeVisible();
    return this;
  }

  async seesScanSentFor(courseId: string): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.at(-1)?.course_id).toBe(courseId);
    return this;
  }

  async seesUpload(): Promise<this> {
    await expect(
      this.phone()
        ? this.page.getByRole("button", { name: "Add scorecard photo" })
        : this.page.getByText("Drop a photo of your card"),
    ).toBeVisible();
    return this;
  }

  async chooseScorecard(): Promise<this> {
    await this.page.locator("[data-slot=dropzone] [data-slot=file-button-input], [data-slot=photo-source-library]").setInputFiles(CARD_PHOTO);
    await expect(this.readButton()).toBeVisible();
    return this;
  }

  private readButton() {
    return this.page.getByRole("button", { name: "Read card", exact: true });
  }

  async seesChosenCard(name: string = CARD_NAME): Promise<this> {
    await expect(this.page.getByText(name)).toBeVisible();
    await expect(this.page.locator('[data-slot=scan-photo] img[src^="data:image/"]')).toBeVisible();
    return this;
  }

  async chooseAnotherPhoto(): Promise<this> {
    await this.choosePhotoWith("Try another photo", ANOTHER_PHOTO);
    return this;
  }

  private async choosePhotoWith(button: string, photo: ReturnType<typeof cardPhoto>): Promise<void> {
    const chooser = this.page.waitForEvent("filechooser");
    await this.page.getByRole("button", { name: button, exact: true }).click();
    if (this.phone()) await this.page.getByRole("button", { name: "Photo Library" }).click();
    await (await chooser).setFiles(photo);
  }

  async addOtherSideWithItsOwnPicture(): Promise<this> {
    await this.choosePhotoWith("Add the other side", { ...cardPhoto(BACK_SIDE), buffer: readFileSync(OTHER_PICTURE) });
    return this;
  }

  private addOtherSideButton() {
    return this.page.getByRole("button", { name: "Add the other side", exact: true });
  }

  async seesAddOtherSide(): Promise<this> {
    await expect(this.addOtherSideButton()).toBeVisible();
    return this;
  }

  async addOtherSide(name: string = BACK_SIDE): Promise<this> {
    await this.choosePhotoWith("Add the other side", cardPhoto(name));
    return this;
  }

  async replacePhoto(number: PhotoNumber, name: string): Promise<this> {
    await this.choosePhotoWith(`Replace photo ${number}`, cardPhoto(name));
    return this;
  }

  async removePhoto(number: PhotoNumber): Promise<this> {
    await this.page.getByRole("button", { name: `Remove photo ${number}`, exact: true }).click();
    return this;
  }

  async seesTwoPhotos(...names: [string, string]): Promise<this> {
    const photos = this.page.locator("[data-slot=scan-photo]");
    await expect(photos).toHaveCount(2);
    for (const [i, name] of names.entries()) {
      const photo = photos.nth(i);
      await expect(photo).toContainText(`Photo ${i + 1}`);
      await expect(photo).toContainText(name);
      await expect(photo.locator('img[src^="data:image/"]')).toBeVisible();
      await expect(photo.getByRole("button", { name: `Replace photo ${i + 1}` })).toBeVisible();
      await expect(photo.getByRole("button", { name: `Remove photo ${i + 1}` })).toBeVisible();
    }
    await expect(this.addOtherSideButton()).toHaveCount(0);
    return this;
  }

  async seesOnlyPhoto(name: string): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-photo]")).toHaveCount(1);
    await expect(this.page.getByRole("button", { name: /^(Replace|Remove) photo/ })).toHaveCount(0);
    return this.seesChosenCard(name);
  }

  async seesEighteenFromTwoPhotos(): Promise<this> {
    await expect(this.page.getByText("Two photos, 18 holes", { exact: true })).toBeVisible();
    await expect(this.page.getByRole("group", { name: "Holes" })).toHaveCount(0);
    return this;
  }

  async seesHolesChosen(holes: 9 | 18): Promise<this> {
    await expect(this.page.getByText("Two photos, 18 holes")).toHaveCount(0);
    await expect(
      this.page.getByRole("group", { name: "Holes" }).getByRole("button", { name: `${holes} holes` }),
    ).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesPhotosRead(names: readonly string[]): Promise<this> {
    await expect.poll(() => this.backend?.photosRead).toEqual(names);
    return this;
  }

  async seesPhotosSentTogether(first: string, second: string): Promise<this> {
    await expect
      .poll(() => this.backend?.scanRequests.at(-1))
      .toMatchObject({ file: first, ocr_text: cardTextOf(first), second_ocr_text: cardTextOf(second) });
    return this;
  }

  async seesPhotoSentAlone(name: string): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.at(-1)?.file).toBe(name);
    expect(this.backend?.scanRequests.at(-1)).not.toHaveProperty("second_ocr_text");
    return this;
  }

  async tapReadBothAgain(): Promise<this> {
    await this.readBothAgainButton().click();
    return this;
  }

  private readBothAgainButton() {
    return this.page.getByRole("button", { name: "Read these photos again", exact: true });
  }

  photosReadNextTime(): this {
    if (this.backend) this.backend.unreadPhotos = {};
    return this;
  }

  async chooseAnotherPhotoAfterFailure(): Promise<this> {
    const card = this.page.locator("[data-slot=scan-upload]");
    await expect(card.getByRole("button", { name: "Try another photo" })).toBeVisible();
    await expect(card.getByRole("button", { name: "Read this photo again" })).toBeVisible();
    await this.choosePhotoWith("Try another photo", ANOTHER_PHOTO);
    return this;
  }

  async markOnCard(row: string): Promise<this> {
    await this.page.getByRole("group", { name: "Also on the card" }).getByRole("checkbox", { name: row }).click();
    return this;
  }

  async seesRowOrder(rows: string[]): Promise<this> {
    const order = this.page.locator("[data-slot=card-row-order]");
    await expect(order.locator("[data-row-index]")).toHaveText(rows.map((row, i) => (i === 0 ? `Name${row}` : row)));
    return this;
  }

  async nameOnCard(name: string): Promise<this> {
    await this.page.getByRole("textbox", { name: "Your name on the card" }).fill(name);
    return this;
  }

  async chooseHoles(holes: 9 | 18): Promise<this> {
    const picker = this.page.getByRole("group", { name: "Holes" });
    await picker.getByRole("button", { name: `${holes} holes` }).click();
    await expect(picker.getByRole("button", { name: `${holes} holes` })).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesNameOnCard(name: string): Promise<this> {
    await expect(this.page.getByRole("textbox", { name: "Your name on the card" })).toHaveValue(name);
    return this;
  }

  async scoresWrittenToPar(): Promise<this> {
    await this.page.getByRole("group", { name: "Scores written as" }).getByRole("button", { name: /^To par/ }).click();
    return this;
  }

  private rowOrder() {
    return this.page.locator("[data-slot=card-row-order]");
  }

  async dragRow(row: string, onto: string): Promise<this> {
    const order = this.rowOrder();
    await order.getByText(row, { exact: true }).dragTo(order.getByText(onto, { exact: true }));
    return this;
  }

  async dragNameTo(row: string): Promise<this> {
    const order = this.rowOrder();
    await order.getByText("Name", { exact: true }).dragTo(order.getByText(row, { exact: true }));
    return this;
  }

  async seesNameBeside(row: string): Promise<this> {
    await expect(this.rowOrder().locator("[data-row-index]").filter({ hasText: "Name" })).toContainText(row);
    return this;
  }

  async seesScanNote(note: string): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.at(-1)?.user_context).toBe(note);
    return this;
  }

  async seesNoScanFailure(): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-failed]")).toHaveCount(0);
    await expect(this.page.getByRole("button", { name: "Read card", exact: true })).toBeVisible();
    return this;
  }

  async tapExtract(): Promise<this> {
    await this.readButton().click();
    return this;
  }

  async seesProcessing(): Promise<this> {
    await expect(
      this.page.locator("[data-slot=scan-progress]").filter({ hasText: "Finding the course…" }),
    ).toBeVisible();
    return this;
  }

  async holdsTheClock(): Promise<this> {
    await this.page.clock.install({ time: new Date("2026-10-15T12:00:00Z") });
    return this;
  }

  async waitFor(ms: number): Promise<this> {
    await this.page.clock.runFor(ms);
    return this;
  }

  async seesReadTakingLong(): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-progress]")).toContainText("Taking longer than usual.");
    return this;
  }

  async seesNoSlowNote(): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-progress]")).not.toContainText("Taking longer than usual.");
    return this;
  }

  async tapCancelRead(): Promise<this> {
    await this.page.getByRole("button", { name: "Cancel", exact: true }).click();
    return this;
  }

  async finishScan(): Promise<this> {
    this.backend?.finishScan();
    return this;
  }

  async finishPhotoReads(): Promise<this> {
    this.backend?.finishPhotoReads();
    return this;
  }

  async seesReview(courseName: string): Promise<this> {
    await expect(this.page.locator("[data-slot=page-title]").filter({ hasText: "Check your card" })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Save round" })).toBeVisible();
    await expect(this.page.getByText(courseName).first()).toBeVisible();
    return this;
  }

  async seesCardPhotos(...labels: string[]): Promise<this> {
    if (this.phone()) await this.page.getByRole("button", { name: "View", exact: true }).click();
    await expect(this.cardPhotos()).toHaveCount(labels.length);
    for (const [i, label] of labels.entries()) await expect(this.cardPhotos().nth(i)).toHaveAccessibleName(label);
    return this;
  }

  async seesDifferentCardPhotos(): Promise<this> {
    const [first, second] = await this.cardPhotos().evaluateAll((images: HTMLImageElement[]) => images.map(({ src }) => src));
    expect(second).not.toBe(first);
    return this;
  }

  private cardPhotos() {
    return this.page.locator("[data-slot=scan-review]").getByRole("img", { name: /^Your scorecard/ });
  }

  private playerChoice() {
    return this.page.locator("[data-slot=player-picker]");
  }

  async seesPlayerChoice(players: { player: number; strokes: (number | null)[] }[]): Promise<this> {
    const choice = this.playerChoice();
    await expect(choice.getByRole("heading", { name: "Which player are you?" })).toBeVisible();
    const options = choice.locator("[data-slot=player-option]");
    await expect(options).toHaveCount(players.length);
    for (const [i, { player, strokes }] of players.entries()) {
      const option = options.nth(i);
      await expect(option).toHaveAccessibleName(`Player ${player}`);
      await expect(option.locator("[data-slot=player-hole]")).toHaveText(
        strokes.map((score, hole) => `${hole + 1}${score ?? "-"}`),
      );
    }
    await expect(this.page.getByRole("button", { name: "Save round" })).toHaveCount(0);
    return this;
  }

  async seesPlayerSelected(player: number): Promise<this> {
    const choice = this.playerChoice();
    await expect(choice.getByRole("radio", { name: `Player ${player}`, exact: true })).toBeChecked();
    await expect(choice.getByRole("radio", { checked: true })).toHaveCount(1);
    await expect(choice.getByRole("button", { name: `Use Player ${player}`, exact: true })).toBeVisible();
    return this;
  }

  async selectPlayer(player: number): Promise<this> {
    await this.playerChoice().getByRole("radio", { name: `Player ${player}`, exact: true }).click();
    return this;
  }

  async confirmPlayer(player: number): Promise<this> {
    await this.playerChoice().getByRole("button", { name: `Use Player ${player}`, exact: true }).click();
    return this;
  }

  async seesScansSent(count: number): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.length).toBe(count);
    return this;
  }

  async tapBackFromPlayers(): Promise<this> {
    await this.playerChoice().getByRole("button", { name: "Back", exact: true }).click();
    return this;
  }

  async tapSave(): Promise<this> {
    await this.page.getByRole("button", { name: "Save round" }).click();
    return this;
  }

  async tapStartOver(): Promise<this> {
    await this.page.getByRole("button", { name: "Start over" }).click();
    return this;
  }

  async seesSaved(): Promise<this> {
    await expect(this.page.getByRole("status").getByRole("heading", { name: "Round saved" })).toBeVisible();
    return this;
  }

  async seesReviewProgress(label: string): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-review] [data-slot=round-progress-tag]")).toHaveText(label);
    return this;
  }

  async seesNoReviewProgress(): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-review]")).toBeVisible();
    await expect(this.page.locator("[data-slot=round-progress-tag]")).toHaveCount(0);
    return this;
  }

  async seesSavedProgress(label: string, note: string): Promise<this> {
    const saved = this.page.locator("[data-slot=scan-saved]");
    await expect(saved.locator("[data-slot=round-progress-tag]")).toHaveText(label);
    await expect(saved.getByText(note, { exact: true })).toBeVisible();
    return this;
  }

  async seesSavedWithoutProgress(): Promise<this> {
    await expect(this.page.locator("[data-slot=scan-saved]")).toBeVisible();
    await expect(this.page.locator("[data-slot=round-progress-tag]")).toHaveCount(0);
    await expect(this.page.getByText(/^Saved with/)).toHaveCount(0);
    return this;
  }

  async seesSavedScore(score: number, toPar: string): Promise<this> {
    const saved = this.page.locator("[data-slot=scan-saved]");
    await expect(saved.locator("[data-slot=stat-value]")).toHaveText(String(score));
    await expect(saved.locator("[data-slot=to-par-pill]")).toHaveText(toPar);
    return this;
  }

  // The test browser has no share sheet, so the image comes down as a file.
  async tapShare(): Promise<this> {
    const download = this.page.waitForEvent("download");
    await this.page.getByRole("button", { name: "Share" }).click();
    this.shared = await download;
    return this;
  }

  async seesSharedImage(fileName: string): Promise<this> {
    expect(this.shared?.suggestedFilename()).toBe(fileName);
    await expect(this.page.getByRole("button", { name: "Share" })).toBeEnabled();
    return this;
  }

  async seesSavedWithoutRound(): Promise<this> {
    const saved = this.page.locator("[data-slot=scan-saved]");
    await expect(saved).toContainText("It's in your rounds, but it couldn't be shown here.");
    await expect(saved.getByRole("button", { name: "Share", exact: true })).toHaveCount(0);
    await expect(saved.getByRole("button", { name: "View round" })).toBeVisible();
    await expect(saved.getByRole("button", { name: "Scan another" })).toBeVisible();
    return this;
  }

  async tapScanAnother(): Promise<this> {
    await this.page.getByRole("button", { name: "Scan another" }).click();
    return this;
  }

  async tapViewRound(): Promise<this> {
    await this.page.getByRole("button", { name: "View round" }).click();
    return this;
  }

  async isAtSavedRound(): Promise<this> {
    await expect(this.page).toHaveURL(/\/rounds\/scanned-\d+$/);
    return this;
  }

  async seesSavedRounds(count: number): Promise<this> {
    expect(this.backend?.store.savedScans).toHaveLength(count);
    return this;
  }

  async seesSavedCourse(courseId: string): Promise<this> {
    expect(this.backend?.store.savedScans.at(-1)?.course_id).toBe(courseId);
    return this;
  }

  async seesLinkedCourse(name: string): Promise<this> {
    await expect(this.page.getByText("Linked", { exact: true })).toBeVisible();
    await expect(this.page.getByText(name, { exact: true }).first()).toBeVisible();
    return this;
  }

  async seesSaveFailed(message: string): Promise<this> {
    await expect(this.page.getByRole("alert")).toContainText(message);
    await expect(this.page.getByRole("button", { name: "Save round" })).toBeEnabled();
    return this;
  }

  async seesCourseHint({ invalid }: { invalid: boolean }): Promise<this> {
    const field = this.page.getByRole("combobox", { name: "Course" });
    await expect(field).toHaveAccessibleDescription("Link a course or type its name to save");
    if (invalid) await expect(field).toHaveAttribute("aria-invalid", "true");
    else await expect(field).not.toHaveAttribute("aria-invalid");
    return this;
  }

  async seesNoCourseHint(): Promise<this> {
    await expect(this.page.getByText("Link a course or type its name to save", { exact: true })).toHaveCount(0);
    return this;
  }

  async seesNoSaveFailure(message: string): Promise<this> {
    await expect(this.page.getByRole("alert").filter({ hasText: message })).toHaveCount(0);
    return this;
  }

  async seesScanFailed(): Promise<this> {
    const banner = this.page.getByRole("alert").filter({ hasText: "Couldn't read this card." });
    await expect(banner).toBeVisible();
    await expect(banner.getByRole("button")).toHaveCount(0);
    await expect(this.page.getByText(CARD_NAME)).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Try another photo" })).toBeVisible();
    await expect(this.readAgainButton()).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Type the scores in instead" })).toHaveCount(0);
    await expect(this.readButton()).toHaveCount(0);
    return this;
  }

  async seesWholeFailure(message: string, title: string = "Couldn't read this card."): Promise<this> {
    const failure = this.page.locator("[data-slot=scan-failed]");
    await expect(failure).toHaveText(`${title} ${message}`);
    await seenInFull(failure, message);
    return this;
  }

  async seesReportSentFor(reason: string, holes: readonly number[]): Promise<this> {
    await expect.poll(() => this.backend?.reportRequests.length).toBe(1);
    const { retry_key: retryKey, ...metadata } = JSON.parse(this.backend!.reportRequests[0].metadata) as Record<string, unknown>;
    expect(retryKey).toMatch(/^[0-9a-f-]{36}$/);
    expect(metadata).toEqual({
      schema_version: 1,
      category: "unreadable_scores",
      stage: "parse",
      http_status: 422,
      reason,
      holes,
    });
    return this;
  }

  async seesReportsSentFor(reason: string, count: number): Promise<this> {
    await expect(this.reportBanner().getByRole("button", { name: "Report sent" })).toBeVisible();
    const sent = this.reportsSent();
    expect(sent).toHaveLength(count);
    expect(new Set(sent.map(({ retry_key }) => retry_key)).size).toBe(count);
    for (const report of sent) {
      expect(report).toEqual({
        retry_key: expect.any(String), schema_version: 1, category: "unreadable_scores", stage: "parse", http_status: 422, reason, holes: [],
      });
    }
    return this;
  }

  async seesOnlyTheUnsavedReportSentAgain(): Promise<this> {
    await expect(this.reportBanner().getByRole("button", { name: "Report sent" })).toBeVisible();
    const [first, second, ...again] = this.reportsSent().map(({ retry_key }) => retry_key);
    expect(second).not.toBe(first);
    expect(again).toEqual([first]);
    return this;
  }

  private reportsSent(): Record<string, unknown>[] {
    return (this.backend?.reportRequests ?? []).map(({ metadata }) => JSON.parse(metadata) as Record<string, unknown>);
  }

  async seesPhotosToReplace(...numbers: PhotoNumber[]): Promise<this> {
    for (const number of [1, 2] as const) {
      const replace = this.page.getByRole("button", { name: `Replace photo ${number}`, exact: true });
      await expect(replace).toHaveClass(numbers.includes(number) ? MAIN_BUTTON : NOT_MAIN_BUTTON);
    }
    await expect(this.readBothAgainButton()).toHaveClass(numbers.length > 0 ? NOT_MAIN_BUTTON : MAIN_BUTTON);
    return this;
  }

  async seesNoPhotoNumber(): Promise<this> {
    await expect(this.page.getByText(/photo \d/i)).toHaveCount(0);
    return this;
  }

  cardReadsNextTime(): this {
    if (this.backend) this.backend.unreadCard = undefined;
    return this;
  }

  scanWorksNextTime(): this {
    if (this.backend) this.backend.scan = scannedCard;
    return this;
  }

  private readAgainButton() {
    return this.page.getByRole("button", { name: "Read this photo again", exact: true });
  }

  private reportBanner() {
    return this.page.getByRole("note").filter({ hasText: /^Should (this photo|these photos) have worked\?/ });
  }

  async tapReadAgain(): Promise<this> {
    await this.readAgainButton().click();
    return this;
  }

  async tapReportScan(): Promise<this> {
    await this.reportBanner().getByRole("button", { name: "Report scan" }).click();
    return this;
  }

  async seesReportDisclaimer(sent: "the photo" | "both photos" = "the photo"): Promise<this> {
    const dialog = this.page.getByRole("alertdialog", { name: "Report this scan?" });
    await expect(dialog).toContainText(`We'll get ${sent} and why `);
    await expect(dialog).toContainText("Nothing about your account goes with it.");
    expect(this.backend?.reportRequests ?? []).toHaveLength(0);
    return this;
  }

  async tapSendReport(): Promise<this> {
    await this.page.getByRole("alertdialog").getByRole("button", { name: "Send report" }).click();
    return this;
  }

  async seesReportSent(): Promise<this> {
    await expect(this.page.getByRole("alertdialog")).toHaveCount(0);
    const sent = this.reportBanner().getByRole("button", { name: "Report sent" });
    await expect(sent).toHaveAttribute("aria-disabled", "true");
    await expect(sent).toBeFocused();
    const requests = this.backend?.reportRequests ?? [];
    expect(requests).toHaveLength(1);
    expect(JSON.parse(requests[0].metadata)).toMatchObject({ category: "extraction_failed", stage: "parse" });
    expect(requests[0].metadata).not.toContain(CARD_NAME);
    return this;
  }

  async seesReportStillSent(): Promise<this> {
    await expect(this.reportBanner().getByRole("button", { name: "Report sent" })).toBeVisible();
    return this;
  }

  async seesReportNotSaved(message: string): Promise<this> {
    const dialog = this.page.getByRole("alertdialog", { name: "Report this scan?" });
    await expect(dialog.getByRole("alert")).toHaveText(message);
    await expect(dialog.getByRole("button", { name: "Send report" })).toBeEnabled();
    return this;
  }

  async seesNoReport(): Promise<this> {
    await expect(this.page.getByRole("button", { name: /^Report (scan|sent)$/ })).toHaveCount(0);
    await expect(this.reportBanner()).toHaveCount(0);
    return this;
  }

  async searchCourse(query: string): Promise<this> {
    await this.page.getByPlaceholder("Search courses…").fill(query);
    return this;
  }

  async pickCourse(name: string): Promise<this> {
    await this.page.locator("[data-slot=course-result]").filter({ hasText: name }).click();
    return this;
  }

  async seesPresetCourse(name: string): Promise<this> {
    await expect(this.page.getByText(name, { exact: true })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Clear course" })).toBeVisible();
    return this;
  }

  async changeCourse(): Promise<this> {
    await this.page.getByRole("button", { name: "Change course" }).click();
    return this;
  }

  async clearPresetCourse(): Promise<this> {
    await this.page.getByRole("button", { name: "Clear course" }).click();
    await expect(this.page.getByPlaceholder("Search courses…")).toBeVisible();
    return this;
  }

  async chooseManualEntry(): Promise<this> {
    await this.page.getByRole("button", { name: "By hand" }).click();
    return this;
  }

  async chooseScanMode(): Promise<this> {
    await this.page.getByRole("button", { name: "Photo", exact: true }).click();
    return this;
  }

  async seesSetup(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Enter scores" })).toBeVisible();
    await expect(this.page.getByText("Drop a photo of your card")).toHaveCount(0);
    return this;
  }

  async searchSetupCourse(query: string): Promise<this> {
    await this.setupSearch().fill(query);
    return this;
  }

  async pickSetupCourse(name: string): Promise<this> {
    await this.page.locator("[data-slot=course-result]").filter({ hasText: name }).click();
    return this;
  }

  async keepTypedCourse(name: string): Promise<this> {
    await this.page.getByRole("button", { name: `Save as “${name}”`, exact: true }).click();
    return this;
  }

  async seesSetupCourse(name: string): Promise<this> {
    await expect(this.page.getByText(name, { exact: true })).toBeVisible();
    await expect(this.setupSearch()).toHaveCount(0);
    return this;
  }

  async changeSetupCourse(label: "Change course" | "Link course"): Promise<this> {
    await this.page.getByRole("button", { name: label }).click();
    return this;
  }

  async seesSetupSearch(query: string): Promise<this> {
    await expect(this.setupSearch()).toHaveValue(query);
    return this;
  }

  private setupSearch() {
    return this.page.getByRole("combobox", { name: /^Course/ });
  }

  async chooseTee(color: string): Promise<this> {
    await this.teeChip(color).click();
    return this;
  }

  async seesTee(color: string): Promise<this> {
    await expect(this.teeChip(color)).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async typeTee(tee: string): Promise<this> {
    await this.teeField().fill(tee);
    return this;
  }

  async seesTypedTee(tee: string): Promise<this> {
    await expect(this.teeField()).toHaveValue(tee);
    return this;
  }

  private teeField() {
    return this.page.getByRole("textbox", { name: "Tee", exact: true });
  }

  private teeChip(color: string) {
    return this.page
      .getByRole("group", { name: "Tee", exact: true })
      .getByRole("button", { name: new RegExp(`^${color}\\b`) });
  }

  private strokesCell(hole: number) {
    return this.page.getByRole("textbox", { name: new RegExp(`^Hole ${hole} strokes`) });
  }

  async typeStrokes(hole: number, strokes: number): Promise<this> {
    await this.strokesCell(hole).fill(String(strokes));
    await expect(this.strokesCell(hole)).toHaveValue(String(strokes));
    return this;
  }

  async typePutts(hole: number, putts: number): Promise<this> {
    await this.page.getByRole("textbox", { name: `Hole ${hole} putts`, exact: true }).fill(String(putts));
    return this;
  }

  private shotsCell(hole: number) {
    return this.page.getByRole("textbox", { name: `Hole ${hole} shots to green`, exact: true });
  }

  private puttsCell(hole: number) {
    return this.page.getByRole("textbox", { name: `Hole ${hole} putts`, exact: true });
  }

  async typeShots(hole: number, shots: number): Promise<this> {
    await this.shotsCell(hole).fill(String(shots));
    return this;
  }

  async clearHole(hole: number, cells: readonly ("strokes" | "putts" | "shots")[]): Promise<this> {
    const cleared = { strokes: this.strokesCell(hole), putts: this.puttsCell(hole), shots: this.shotsCell(hole) };
    for (const cell of cells) {
      await cleared[cell].fill("");
      await expect(cleared[cell]).toHaveValue("");
    }
    return this;
  }

  async seesHoleFigures(hole: number, figures: { strokes: string; putts: string; shots: string }): Promise<this> {
    await expect(this.strokesCell(hole)).toHaveValue(figures.strokes);
    await expect(this.puttsCell(hole)).toHaveValue(figures.putts);
    await expect(this.shotsCell(hole)).toHaveValue(figures.shots);
    return this;
  }

  async seesNoShotsInputs(): Promise<this> {
    await expect(this.page.getByRole("textbox", { name: /^Hole \d+ shots to green/ })).toHaveCount(0);
    return this;
  }

  async seesShotsInputs(count: number): Promise<this> {
    await expect(this.page.getByRole("textbox", { name: /^Hole \d+ shots to green/ })).toHaveCount(count);
    return this;
  }

  async seesSaveWaiting(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Save round" })).toBeDisabled();
    return this;
  }

  async seesSaveReady(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Save round" })).toBeEnabled();
    return this;
  }

  async seesSavedBlankHole(hole: number): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1)?.hole_scores.find((score) => score.hole_number === hole);
    expect(saved).toMatchObject({ strokes: null, putts: null, shots_to_green: null });
    return this;
  }

  async seesHoles(holes: readonly number[]): Promise<this> {
    await expect(this.page.getByRole("textbox", { name: /^Hole \d+ strokes/ })).toHaveCount(holes.length);
    for (const hole of holes) await expect(this.strokesCell(hole)).toBeVisible();
    return this;
  }

  private whatToCheck() {
    return this.page.locator("[data-slot=scores-to-check]");
  }

  async seesReasons(title: string, reasons: string[]): Promise<this> {
    await expect(this.whatToCheck()).toContainText(title);
    await expect(this.whatToCheck().getByRole("listitem")).toHaveText(reasons);
    return this;
  }

  async seesScoresToCheck(holes: number[]): Promise<this> {
    await expect(this.whatToCheck()).toContainText("ringed below");
    await expect(this.page.locator("td[data-check]")).toHaveCount(holes.length);
    for (const hole of holes) {
      await expect(this.page.getByRole("textbox", { name: `Hole ${hole} strokes, to check` })).toBeVisible();
    }
    return this;
  }

  async seesNothingToCheck(): Promise<this> {
    await expect(this.whatToCheck()).toHaveCount(0);
    await expect(this.page.locator("td[data-check]")).toHaveCount(0);
    return this;
  }

  async seesRoundScore(score: number): Promise<this> {
    const scoreRow = this.page
      .locator("[data-slot=round-scorecard] tr")
      .filter({ has: this.page.locator("th", { hasText: /^Score$/ }) });
    await expect(scoreRow.locator("td").last()).toHaveText(String(score));
    return this;
  }

  async keepCardName(name: string): Promise<this> {
    await this.page.getByRole("button", { name: `Save as "${name}" without linking` }).click();
    await expect(this.page.getByText("Custom name · not linked to a course")).toBeVisible();
    return this;
  }

  async pickReviewTee(color: string): Promise<this> {
    await this.chooseTee(color);
    await this.seesTee(color);
    return this;
  }

  async typeReviewTee(tee: string): Promise<this> {
    return this.typeTee(tee);
  }

  async seesSavedTee(tee: string): Promise<this> {
    expect(this.backend?.store.savedScans.at(-1)?.tee_box).toBe(tee);
    return this;
  }

  async seesSavedStrokes(hole: number, strokes: number): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.hole_scores.find((score) => score.hole_number === hole)?.strokes).toBe(strokes);
    return this;
  }

  async seesSavedPutts(hole: number, putts: number): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.hole_scores.find((score) => score.hole_number === hole)?.putts).toBe(putts);
    return this;
  }

  async seesSavedShots(hole: number, shots: number): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.hole_scores.find((score) => score.hole_number === hole)?.shots_to_green).toBe(shots);
    return this;
  }

  async seesSavedWithoutWhatWasWorkedOut(): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.hole_scores.length).toBeGreaterThan(0);
    for (const score of saved?.hole_scores ?? []) expect(score).not.toHaveProperty("calculated");
    return this;
  }

  async seesSavedNine(nine: PlayedNine | null): Promise<this> {
    expect(this.backend?.store.savedScans.at(-1)?.nine ?? null).toBe(nine);
    return this;
  }

  async seesSavedHoles(holes: readonly number[]): Promise<this> {
    expect(this.backend?.store.savedScans.at(-1)?.hole_scores.map((score) => score.hole_number)).toEqual(holes);
    return this;
  }

  async seesParsOnTheCard(...nines: (readonly (number | null)[])[]): Promise<this> {
    const row = this.page
      .locator("[data-slot=round-scorecard] tr")
      .filter({ has: this.page.locator("th", { hasText: /^Par$/ }) });
    for (const [n, pars] of nines.entries()) {
      for (const [i, par] of pars.entries()) {
        await expect(row.locator("td").nth(n * (pars.length + 1) + i)).toHaveText(par == null ? "-" : String(par));
      }
    }
    return this;
  }

  async seesNoCardFactsSavedOn(holes: readonly number[]): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    const named = (hole: number | string) => holes.includes(Number(hole));
    expect(saved?.hole_scores.some((score) => named(score.hole_number))).toBe(true);
    expect((saved?.course_holes ?? []).filter((hole) => named(hole.hole_number) && (hole.par != null || hole.handicap != null))).toEqual([]);
    expect(Object.keys(saved?.tee_yardages ?? {}).filter(named)).toEqual([]);
    expect((saved?.all_tees ?? []).flatMap((tee) => Object.keys(tee.hole_yardages ?? {}).filter(named))).toEqual([]);
    return this;
  }

  async seesCardFactsSavedOn(holes: readonly number[]): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.course_holes?.filter((hole) => holes.includes(hole.hole_number) && hole.par != null)).toHaveLength(holes.length);
    expect(Object.keys(saved?.tee_yardages ?? {}).map(Number)).toEqual(holes);
    return this;
  }

  private nineButton(nine: PlayedNine) {
    return this.page.getByRole("group", { name: "Nine played" }).getByRole("button", { name: NINE_LABELS[nine] });
  }

  async chooseNine(nine: PlayedNine): Promise<this> {
    await this.nineButton(nine).click();
    return this.seesNine(nine);
  }

  async seesNine(nine: PlayedNine): Promise<this> {
    await expect(this.nineButton(nine)).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesNoNineChoice(): Promise<this> {
    await expect(this.page.getByRole("group", { name: "Nine played" })).toHaveCount(0);
    return this;
  }

  private courseHolesButton(holes: 9 | 18) {
    return this.page.getByRole("group", { name: "Course holes", exact: true }).getByRole("button", { name: `${holes} holes` });
  }

  async chooseCourseHoles(holes: 9 | 18): Promise<this> {
    await this.courseHolesButton(holes).click();
    return this.seesCourseHoles(holes);
  }

  async seesCourseHoles(holes: 9 | 18): Promise<this> {
    await expect(this.courseHolesButton(holes)).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesNoCourseHolesField(): Promise<this> {
    await expect(this.page.getByRole("group", { name: "Course holes", exact: true })).toHaveCount(0);
    return this;
  }

  async seesSavedCourseHoles(holes: 9 | 18 | null): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved).toBeDefined();
    expect(saved?.course_total_holes ?? null).toBe(holes);
    return this;
  }

  async seesSavedCourseName(name: string): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.course_id ?? null).toBeNull();
    expect(saved?.course_name).toBe(name);
    return this;
  }

  async startEntering(): Promise<this> {
    await this.page.getByRole("button", { name: "Enter scores" }).click();
    return this;
  }

  async seesBlankCard(): Promise<this> {
    await expect(this.page.locator("[data-slot=page-title]").filter({ hasText: "Enter your scores" })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Save round" })).toBeVisible();
    await expect(this.strokesCell(1)).toHaveValue("");
    return this;
  }

  async leaveTo(label: string): Promise<this> {
    await this.page.getByRole("link", { name: label, exact: true }).click();
    await expect(this.title()).toHaveCount(0);
    return this;
  }

  async returnToScan(): Promise<this> {
    await this.page.getByRole("link", { name: "Scan Scorecard", exact: true }).click();
    return this;
  }

  async capture(name: string, { maskScanAnimation = false } = {}): Promise<this> {
    const animation = this.page.locator("[data-slot=scan-progress] > div").first();
    const mask = maskScanAnimation ? [animation, animation.locator(":scope > div")] : [];
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, { ...captureOptions(), mask });
    return this;
  }
}

export const test = base.extend<{ scan: ScanRobot }>({
  scan: async ({ page }, provide) => {
    await provide(new ScanRobot(page));
  },
});
