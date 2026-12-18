import { type Locator, type Page } from "@playwright/test";
import { test as base, expect } from "../../../testing/playwright";
import { FakeSession } from "../../../testing/fakes/FakeSession";
import { switchToDark } from "../../../testing/theme";
import { captureOptions, readyForCapture } from "../../../testing/fullPageCapture";
import type { TourScreen } from "../components/demoTour";

const FROZEN_NOW = new Date("2026-06-02T18:00:00.000Z");

const UNTIL: Record<TourScreen | "handicapTap", number> = {
  dashboard: 10_500,
  handicapTap: 13_000,
  handicap: 14_000,
  analytics: 17_000,
  profile: 20_000,
};

const SETTLE_MS = 500;

const TICK_MS = 250;

const TAP_TOLERANCE_PX = 4;

export class DemoTourRobot {
  private readonly page: Page;
  private elapsed = 0;

  constructor(page: Page) {
    this.page = page;
  }

  private screen(): Locator {
    return this.page.locator("[data-slot=demo-tour-screen]").locator("visible=true").last();
  }

  async open(): Promise<this> {
    await this.page.clock.install({ time: FROZEN_NOW });
    await FakeSession.install(this.page, { signedOut: true });
    await this.page.goto("/");
    await expect(this.page.getByRole("heading", { level: 1 })).toBeVisible();
    return this;
  }

  async switchToDark(): Promise<this> {
    await switchToDark(this.page);
    return this;
  }

  async waitsFor(step: keyof typeof UNTIL): Promise<this> {
    const target = UNTIL[step] + SETTLE_MS;
    while (this.elapsed < target) {
      await this.page.clock.runFor(TICK_MS);
      this.elapsed += TICK_MS;
    }
    return this;
  }

  async seesDashboard(): Promise<this> {
    await expect(this.screen()).toHaveAttribute("data-screen", "dashboard");
    await expect(this.screen().getByText("Presidio Golf Course").first()).toBeVisible();
    return this;
  }

  async seesTapOnHandicap(): Promise<this> {
    const tap = await this.page.locator("[data-slot=demo-tap]").boundingBox();
    const handicap = await this.screen()
      .locator("button")
      .filter({ hasText: /^Handicap/ })
      .locator("visible=true")
      .first()
      .boundingBox();
    expect(tap, "the tap").not.toBeNull();
    expect(handicap, "the handicap button").not.toBeNull();
    const centre = (box: { x: number; y: number; width: number; height: number }) => ({
      x: box.x + box.width / 2,
      y: box.y + box.height / 2,
    });
    expect(Math.abs(centre(tap!).x - centre(handicap!).x)).toBeLessThan(TAP_TOLERANCE_PX);
    expect(Math.abs(centre(tap!).y - centre(handicap!).y)).toBeLessThan(TAP_TOLERANCE_PX);
    return this;
  }

  async seesHandicapSheet(): Promise<this> {
    await expect(this.screen()).toHaveAttribute("data-screen", "handicap");
    await expect(this.screen().locator("[data-slot=sheet-content]")).toContainText("Handicap index");
    return this;
  }

  async seesAnalytics(): Promise<this> {
    await expect(this.screen()).toHaveAttribute("data-screen", "analytics");
    await expect(this.screen().getByText(/^24 rounds$/).locator("visible=true").first()).toBeVisible();
    return this;
  }

  async seesProfile(): Promise<this> {
    await expect(this.screen()).toHaveAttribute("data-screen", "profile");
    await expect(this.screen().locator("[data-slot=shape-card]").first()).toBeAttached();
    return this;
  }

  async seesPageStillScrolls(): Promise<this> {
    await this.page.mouse.move(200, 400);
    await this.page.mouse.wheel(0, 400);
    await expect.poll(() => this.page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
    return this;
  }

  async capture(name: string): Promise<this> {
    await readyForCapture(this.page, false);
    await expect(this.page).toHaveScreenshot(name, captureOptions(false));
    return this;
  }
}

export const test = base.extend<{ tour: DemoTourRobot }>({
  tour: async ({ page }, provide) => {
    await provide(new DemoTourRobot(page));
  },
});
