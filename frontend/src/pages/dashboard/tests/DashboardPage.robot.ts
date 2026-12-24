import { type Page } from "@playwright/test";
import { test as base, expect } from "../../../testing/playwright";
import { FakeSession } from "../../../testing/fakes/FakeSession";
import { FakeBackend, TEST_USER, type FakeBackendSeed } from "../../../testing/fakes/FakeBackend";
import {
  appCounts,
  dashboardGoalReport,
  dashboardUser,
  emptyDashboard,
  newGolfer,
  populatedDashboard,
  unratedDashboard,
} from "../../../testing/fixtures/dashboard";
import { storedRounds } from "../../../testing/fixtures/rounds";
import { switchToDark } from "../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../testing/fullPageCapture";
import { FIRST_ROUND } from "../present";

const FROZEN_NOW = "2026-06-15T18:00:00.000Z";

export class DashboardRobot {
  private readonly page: Page;
  private backend = new FakeBackend();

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

  async open(seed: FakeBackendSeed = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await this.page.clock.setFixedTime(new Date(FROZEN_NOW));
    this.backend = await FakeSession.install(this.page, {
      rounds: storedRounds,
      handicapIndex: 12.4,
      dashboard: populatedDashboard,
      profile: dashboardUser,
      goalReport: dashboardGoalReport,
      ...seed,
    });
    await this.page.goto("/");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await this.seesGreeting();
    await expect(this.page.locator("[data-slot=last-round-card]").locator("visible=true")).toBeVisible();
    return this;
  }

  async openAsOwner(seed: FakeBackendSeed = { appCounts }): Promise<this> {
    return this.open({ user: { ...TEST_USER, is_app_owner: true }, ...seed });
  }

  async seesCountsFailed(): Promise<this> {
    await expect(this.page.getByRole("alert")).toContainText("User and scan counts failed to load.");
    return this;
  }

  async retryCounts(): Promise<this> {
    this.backend.appCounts = appCounts;
    await this.page.getByRole("button", { name: "Retry" }).click();
    return this;
  }

  private appCountsCard() {
    return this.page.getByRole("region", { name: "Users and scans" });
  }

  async seesUsersAndTallies(users: string, worked: number, failed: number): Promise<this> {
    await expect(this.appCountsCard().getByText(users, { exact: true })).toBeAttached();
    await expect(this.appCountsCard().getByRole("img", { name: `${worked} worked, ${failed} failed` })).toBeVisible();
    await expect(this.appCountsCard().locator("[data-slot=tally-mark][data-worked=true]")).toHaveCount(worked);
    await expect(this.appCountsCard().locator("[data-slot=tally-mark][data-worked=false]")).toHaveCount(failed);
    return this;
  }

  async doesNotSeeAppCounts(): Promise<this> {
    await expect(this.appCountsCard()).toHaveCount(0);
    return this;
  }

  async openWithUnratedRounds(): Promise<this> {
    return this.open({ dashboard: unratedDashboard });
  }

  async seesUnratedNote(): Promise<this> {
    await expect(this.page.getByText("These rounds have no course rating or slope")).toBeVisible();
    return this;
  }

  async openAsNewGolfer(): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await this.page.clock.setFixedTime(new Date(FROZEN_NOW));
    await FakeSession.install(this.page, {
      rounds: [],
      handicapIndex: null,
      dashboard: emptyDashboard,
      profile: newGolfer,
    });
    await this.page.goto("/");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await this.seesGreeting();
    return this;
  }

  async openFailed(): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await this.page.clock.setFixedTime(new Date(FROZEN_NOW));
    await FakeSession.install(this.page, {
      rounds: storedRounds,
      handicapIndex: 12.4,
      dashboard: undefined,
      profile: dashboardUser,
    });
    await this.page.goto("/");
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    return this;
  }

  async seesLoadError(): Promise<this> {
    await expect(this.page.locator("[data-slot=page-title]")).toHaveText("Dashboard");
    await expect(this.page.getByRole("alert")).toContainText("Dashboard data failed to load.");
    await expect(this.page.getByRole("button", { name: "Retry" })).toBeVisible();
    return this;
  }

  private firstRoundCard() {
    return this.page.getByRole("region", { name: FIRST_ROUND.title }).locator("visible=true");
  }

  async seesFirstRoundOffer(): Promise<this> {
    await expect(this.firstRoundCard()).toBeVisible();
    await expect(this.firstRoundCard().getByRole("link", { name: FIRST_ROUND.action })).toBeVisible();
    return this;
  }

  async seesNoEmptyFigures(): Promise<this> {
    for (const slot of ["last-round-card", "scoring-average-card", "best-round-card", "score-mix-card", "goal-card", "recent-rounds"]) {
      await expect(this.page.locator(`[data-slot=${slot}]`)).toHaveCount(0);
    }
    return this;
  }

  async scanFirstRound(): Promise<this> {
    await this.firstRoundCard().getByRole("link", { name: FIRST_ROUND.action }).click();
    return this;
  }

  async isAtScan(): Promise<this> {
    await expect(this.page).toHaveURL(/\/scan$/);
    return this;
  }

  async seesGreeting(): Promise<this> {
    await expect(this.page.getByRole("heading", { name: /Test$/ }).locator("visible=true")).toBeVisible();
    await expect(this.page.getByText(/^Good evening/).locator("visible=true").first()).toBeVisible();
    return this;
  }

  async seesScoringAverage(label: string): Promise<this> {
    await expect(
      this.page.locator("[data-slot=scoring-average-card]").locator("visible=true").locator("[data-slot=stat-value]"),
    ).toContainText(label);
    return this;
  }

  async seesLastRound(course: string, score: string): Promise<this> {
    const card = this.page.locator("[data-slot=last-round-card]").locator("visible=true");
    await expect(card).toContainText(course);
    await expect(card).toContainText(score);
    await expect(card.getByRole("img", { name: /^Running score to par/ })).toBeVisible();
    return this;
  }

  async seesScoreMixLegendInsideItsCard(): Promise<this> {
    const card = this.page.locator("[data-slot=score-mix-card]").locator("visible=true");
    const legend = card.locator("[data-slot=score-mix-donut] ul");
    await expect(legend).toBeVisible();
    const [cardBox, legendBox] = await Promise.all([card.boundingBox(), legend.boundingBox()]);
    expect(legendBox!.x + legendBox!.width).toBeLessThanOrEqual(cardBox!.x + cardBox!.width);
    expect(await legend.evaluate((el) => el.scrollWidth - el.clientWidth)).toBe(0);
    return this;
  }

  async openHandicapSheet(): Promise<this> {
    await this.page.getByRole("button", { name: /^Handicap/ }).locator("visible=true").click();
    return this;
  }

  async closeHandicapSheet(): Promise<this> {
    await this.page.getByRole("button", { name: "Close" }).click();
    return this;
  }

  async seesHandicapSheet(): Promise<this> {
    await expect(this.page.getByRole("heading", { name: "Handicap index" })).toBeVisible();
    await expect(this.page.getByLabel("Handicap index").getByText("Recent rounds")).toBeVisible();
    await expect(this.page.locator("[data-slot=sheet-overlay]")).toBeVisible();
    return this;
  }

  async doesNotSeeHandicapSheet(): Promise<this> {
    await expect(this.page.getByRole("heading", { name: "Handicap index" })).toHaveCount(0);
    return this;
  }

  async openLastRound(): Promise<this> {
    await this.page.locator("[data-slot=last-round-card]").locator("visible=true").click();
    return this;
  }

  async openBestRound(): Promise<this> {
    await this.page.locator("[data-slot=best-round-card]").locator("visible=true").click();
    return this;
  }

  async openRecentRound(course: string): Promise<this> {
    await this.page
      .locator("[data-slot=recent-rounds]")
      .locator("visible=true")
      .locator("[data-slot=round-preview]")
      .filter({ hasText: course })
      .first()
      .click();
    return this;
  }

  async seeAllRounds(): Promise<this> {
    await this.page.getByRole("link", { name: "See all" }).locator("visible=true").click();
    return this;
  }

  async isAtRounds(): Promise<this> {
    await expect(this.page).toHaveURL(/\/rounds$/);
    return this;
  }

  async isAtRound(id: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`/rounds/${id}$`));
    return this;
  }

  async tapGoal(): Promise<this> {
    await this.page.locator("[data-slot=goal-card]").locator("visible=true").tap();
    return this;
  }

  async isAtLab(): Promise<this> {
    await expect(this.page).toHaveURL(/\/analytics\?tab=profile$/);
    return this;
  }

  async capture(name: string, options: { fullPage?: boolean } = {}): Promise<this> {
    await readyForCapture(this.page, options.fullPage);
    await expect(this.page).toHaveScreenshot(name, captureOptions(options.fullPage));
    return this;
  }
}

export const test = base.extend<{ dashboard: DashboardRobot }>({
  dashboard: async ({ page }, provide) => {
    await provide(new DashboardRobot(page));
  },
});
