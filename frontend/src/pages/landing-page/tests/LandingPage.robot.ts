import { fileURLToPath } from "node:url";
import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../testing/playwright";
import { FakeSession } from "../../../testing/fakes/FakeSession";
import { TEST_USER, type FakeBackend } from "../../../testing/fakes/FakeBackend";
import type { UnreadCard } from "../../../testing/fakes/scanResponses";
import { seenInFull } from "../../../testing/seenInFull";
import { SCANNED_COURSE_NAME, scannedCard, twoGolfersNine } from "../../../testing/fixtures/scan";
import type { PlayedNine } from "../../../domain";
import { BACK_HOLES, FRONT_HOLES } from "../../../domain/course";
import type { ScanDto } from "../../../types/api";
import { expectTheme, switchToDark } from "../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../testing/fullPageCapture";

const CARD_PHOTO = fileURLToPath(new URL("../../../../public/hero/physical-card.jpg", import.meta.url));
const CARD_NAME = "physical-card.jpg";
const HERO_ALT = "A paper scorecard held over a golf cart";

export class LandingRobot {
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

  async open({
    scanFails = false,
    reportStorage = false,
    scan = scannedCard,
    severalPlayers = false,
    unreadCard,
  }: {
    scanFails?: boolean;
    reportStorage?: boolean;
    scan?: ScanDto;
    severalPlayers?: boolean;
    unreadCard?: UnreadCard;
  } = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    this.backend = await FakeSession.install(this.page, {
      signedOut: true,
      scan: scanFails ? undefined : scan,
      scanPlayers: severalPlayers ? twoGolfersNine : undefined,
      reportStorage,
      unreadCard,
    });
    await this.page.goto("/");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.page.getByRole("heading", { level: 1 })).toBeVisible();
    return this;
  }

  async reload(): Promise<this> {
    await this.page.reload();
    await expect(this.page.getByRole("heading", { level: 1 })).toBeVisible();
    return this;
  }

  async tapThemeToggle(): Promise<this> {
    await this.page.getByRole("button", { name: "Toggle dark mode" }).click();
    return this;
  }

  async seesTheme(theme: "light" | "dark"): Promise<this> {
    await expectTheme(this.page, theme);
    return this;
  }

  async seesHeadline(text: string): Promise<this> {
    await expect(this.page.getByRole("heading", { level: 1 })).toContainText(text);
    return this;
  }

  async seesScanner(): Promise<this> {
    await expect(this.page.getByRole("button", { name: "Try it with a photo" })).toBeInViewport();
    return this;
  }

  async seesHeroPhoto(shown = true): Promise<this> {
    await expect(this.page.getByRole("img", { name: HERO_ALT })).toHaveCount(shown ? 1 : 0);
    if (shown) await expect(this.page.locator("[data-slot=scanner-demo]")).toContainText("1. Snap a photo");
    return this;
  }

  async chooseScorecard(): Promise<this> {
    await this.page.locator('input[type="file"]').setInputFiles(CARD_PHOTO);
    await expect(this.page.getByRole("button", { name: "Scan my scorecard" })).toBeVisible();
    return this;
  }

  async seesChosenCard(): Promise<this> {
    await expect(this.page.getByText(CARD_NAME)).toBeVisible();
    await expect(this.page.locator('img[src^="data:image/"]')).toBeVisible();
    return this;
  }

  private playerChoice() {
    return this.page.locator("[data-slot=player-picker]");
  }

  async seesPlayerChoice(players: number): Promise<this> {
    await expect(this.playerChoice().getByRole("heading", { name: "Which player are you?" })).toBeVisible();
    await expect(this.playerChoice().locator("[data-slot=player-option]")).toHaveCount(players);
    await expect(this.page.getByRole("alert")).toHaveCount(0);
    await expect(this.page.getByRole("button", { name: "Report scan" })).toHaveCount(0);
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

  async seesScanSentAs(userContext: string): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.at(-1)?.user_context).toBe(userContext);
    return this;
  }

  async seesScannedScore(score: number): Promise<this> {
    const scoreRow = this.page
      .locator("[data-slot=round-scorecard] tr")
      .filter({ has: this.page.locator("th", { hasText: /^Score$/ }) });
    await expect(scoreRow.locator("td").last()).toHaveText(String(score));
    return this;
  }

  async seesScanFailed(): Promise<this> {
    await expect(this.page.getByRole("alert")).toContainText("Couldn't read this card.");
    await expect(this.page.getByRole("alert").getByRole("button")).toHaveCount(0);
    await expect(this.page.getByText(CARD_NAME)).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Scan my scorecard" })).toBeVisible();
    return this;
  }

  async seesWholeFailure(message: string): Promise<this> {
    const failure = this.page.getByRole("alert");
    await expect(failure).toContainText(message);
    await seenInFull(failure, message);
    return this;
  }

  private reportBanner() {
    return this.page.getByRole("note").filter({ hasText: "Should this photo have worked?" });
  }

  async seesReportOffered(): Promise<this> {
    await expect(this.reportBanner().getByRole("button", { name: "Report scan" })).toBeVisible();
    return this;
  }

  async tapReportScan(): Promise<this> {
    await this.reportBanner().getByRole("button", { name: "Report scan" }).click();
    return this;
  }

  async tapSendReport(): Promise<this> {
    const dialog = this.page.getByRole("alertdialog", { name: "Report this scan?" });
    await expect(dialog).toContainText("Nothing about your account goes with it.");
    await dialog.getByRole("button", { name: "Send report" }).click();
    return this;
  }

  async seesReportSent(): Promise<this> {
    await expect(this.reportBanner().getByRole("button", { name: "Report sent" })).toBeVisible();
    const sent = this.backend?.reportRequests ?? [];
    expect(sent).toHaveLength(1);
    expect(sent[0].metadata).not.toContain(CARD_NAME);
    return this;
  }

  async chooseHoles(holes: 9 | 18): Promise<this> {
    const picker = this.page.getByRole("group", { name: "Holes" });
    await picker.getByRole("button", { name: `${holes} holes` }).click();
    await expect(picker.getByRole("button", { name: `${holes} holes` })).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesScanToldNineHoles(): Promise<this> {
    await expect.poll(() => this.backend?.scanRequests.at(-1)?.user_context).toContain("9 holes played");
    return this;
  }

  async seesOneNine(): Promise<this> {
    const card = this.page.locator("[data-slot=round-scorecard]");
    await expect(card.getByText("Out", { exact: true })).toBeVisible();
    await expect(card.getByText("In", { exact: true })).toHaveCount(0);
    return this;
  }

  async tapScan(): Promise<this> {
    await this.page.getByRole("button", { name: "Scan my scorecard" }).click();
    return this;
  }

  async tapScanAnother(): Promise<this> {
    const button = this.page.getByRole("button", { name: "Scan another" });
    await expect(button).toBeInViewport();
    await button.click();
    return this;
  }

  async seesScannedCard(): Promise<this> {
    await expect(this.page.getByRole("heading", { level: 1, name: "Here’s your round." })).toBeVisible();
    await expect(this.page.getByText(`${SCANNED_COURSE_NAME} ·`, { exact: false })).toBeVisible();
    await expect(this.page.getByRole("button", { name: "Scan another" })).toBeVisible();
    return this;
  }

  async tapSignIn(): Promise<this> {
    await this.page.getByRole("link", { name: "Have an account? Sign in" }).click();
    return this;
  }

  async signIn(): Promise<this> {
    await this.page.getByLabel("Email", { exact: true }).fill(TEST_USER.email);
    await this.page.getByLabel("Password", { exact: true }).fill("password");
    await this.page.getByRole("button", { name: "Sign in", exact: true }).click();
    return this;
  }

  async seesScanWaitingToSave(): Promise<this> {
    await expect(this.page).toHaveURL(/\/scan$/);
    await expect(this.page.locator("[data-slot=page-title]").filter({ hasText: "Check your card" })).toBeVisible();
    await expect(this.page.getByText(SCANNED_COURSE_NAME).first()).toBeVisible();
    return this;
  }

  async seesNinePlayed(nine: "Front nine" | "Back nine"): Promise<this> {
    const picker = this.page.getByRole("group", { name: "Nine played" });
    await expect(picker.getByRole("button", { name: nine })).toHaveAttribute("aria-pressed", "true");
    return this;
  }

  async seesNineSaved(nine: PlayedNine, score: number): Promise<this> {
    const saved = this.backend?.store.savedScans.at(-1);
    expect(saved?.nine).toBe(nine);
    expect(saved?.hole_scores.map((hole) => hole.hole_number)).toEqual(nine === "front" ? FRONT_HOLES : BACK_HOLES);
    expect(saved?.hole_scores.reduce((total, hole) => total + (hole.strokes ?? 0), 0)).toBe(score);
    return this;
  }

  async tapSaveRound(): Promise<this> {
    await this.page.getByRole("button", { name: "Save round" }).click();
    return this;
  }

  async seesRoundSaved(): Promise<this> {
    await expect(this.page.getByRole("status").getByRole("heading", { name: "Round saved" })).toBeVisible();
    return this;
  }

  async seesNoKeptScan(): Promise<this> {
    expect(await this.page.evaluate(() => localStorage.getItem("pendingScan"))).toBeNull();
    return this;
  }

  async goesTo(path: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`${path}$`));
    return this;
  }

  async tapSignUp(name: "Sign up" | "Sign up free" | "sign up free" = "Sign up"): Promise<this> {
    await this.page.getByRole("link", { name, exact: true }).click();
    return this;
  }

  async capture(name: string): Promise<this> {
    await this.page.evaluate(() => window.scrollTo(0, 0));
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, captureOptions());
    return this;
  }
}

export const test = base.extend<{ landing: LandingRobot }>({
  landing: async ({ page }, provide) => {
    await provide(new LandingRobot(page));
  },
});
