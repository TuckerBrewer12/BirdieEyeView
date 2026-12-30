import { type Page } from "@playwright/test";
import { test as base, expect } from "../../testing/playwright";
import { FakeSession } from "../../testing/fakes/FakeSession";

export class AppFilesRobot {
  private readonly page: Page;
  private pageLoads = 0;

  constructor(page: Page) {
    this.page = page;
  }

  async openLanding({ failing, times }: { failing: "script" | "stylesheet"; times: number }): Promise<this> {
    await FakeSession.install(this.page, { signedOut: true });
    let left = times;
    this.page.on("request", (request) => {
      if (request.resourceType() === "document") this.pageLoads += 1;
    });
    await this.page.route(/\/assets\/index-[^/]*\.(js|css)$/, async (route) => {
      const isFailing = route.request().url().endsWith(failing === "script" ? ".js" : ".css");
      if (!isFailing || left === 0) return route.fallback();
      left -= 1;
      return route.fulfill({ status: 502, body: "bad gateway" });
    });
    await this.page.goto("/");
    return this;
  }

  async seesLanding(): Promise<this> {
    await expect(this.page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 10_000 });
    await expect(this.page.locator("body")).toHaveCSS("margin", "0px", { timeout: 10_000 });
    return this;
  }

  async seesPageLoads(count: number): Promise<this> {
    await expect.poll(() => this.pageLoads).toBe(count);
    return this;
  }
}

export const test = base.extend<{ files: AppFilesRobot }>({
  files: async ({ page }, provide) => {
    await provide(new AppFilesRobot(page));
  },
});
