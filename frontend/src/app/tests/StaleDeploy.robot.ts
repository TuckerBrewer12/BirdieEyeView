import { type Page } from "@playwright/test";
import { test as base, expect } from "../../testing/playwright";
import { FakeSession } from "../../testing/fakes/FakeSession";
import { switchToDark } from "../../testing/theme";
import { captureOptions, readyForCapture } from "../../testing/fullPageCapture";

const SIGN_IN_PAGES_MARKER = "New here?";

export class StaleDeployRobot {
  private readonly page: Page;
  private pageLoads = 0;
  private refusedFiles = 0;

  constructor(page: Page) {
    this.page = page;
  }

  async openLandingWithSignInFileGone({ untilReload }: { untilReload: boolean }): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    await FakeSession.install(this.page, { signedOut: true });
    this.page.on("request", (request) => {
      if (request.resourceType() === "document") this.pageLoads += 1;
    });
    await this.page.route("**/assets/*.js", async (route) => {
      const response = await route.fetch();
      const stillGone = !untilReload || this.pageLoads < 2;
      if (stillGone && (await response.text()).includes(SIGN_IN_PAGES_MARKER)) {
        this.refusedFiles += 1;
        await route.abort("failed");
        return;
      }
      await route.fulfill({ response });
    });
    await this.page.goto("/");
    await expect(this.page.getByRole("heading", { level: 1 })).toBeVisible();
    return this;
  }

  async blockSessionStorage(): Promise<this> {
    await this.page.addInitScript(() => {
      Object.defineProperty(window, "sessionStorage", {
        get() {
          throw new DOMException("denied", "SecurityError");
        },
      });
    });
    return this;
  }

  async waitsForSignInFileToBeRefused(): Promise<this> {
    await expect.poll(() => this.refusedFiles, { timeout: 10_000 }).toBeGreaterThan(0);
    return this;
  }

  async tapSignIn(): Promise<this> {
    await this.page.getByRole("link", { name: "Sign in", exact: true }).click();
    return this;
  }

  async tapReload(): Promise<this> {
    await this.page.getByRole("button", { name: "Reload" }).click();
    return this;
  }

  async seesSignIn(): Promise<this> {
    await expect(this.page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
    await expect(this.page).toHaveURL(/\/login$/);
    return this;
  }

  async seesReloadOffered(): Promise<this> {
    await expect(this.page.getByRole("alert")).toContainText("Something went wrong");
    await expect(this.page.getByRole("button", { name: "Reload" })).toBeVisible();
    return this;
  }

  async switchToDark(): Promise<this> {
    await switchToDark(this.page);
    return this;
  }

  async capture(name: string): Promise<this> {
    await this.page.mouse.move(0, 0);
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, captureOptions());
    return this;
  }

  async seesPageLoads(count: number): Promise<this> {
    await expect.poll(() => this.pageLoads).toBe(count);
    return this;
  }
}

export const test = base.extend<{ stale: StaleDeployRobot }>({
  stale: async ({ page }, provide) => {
    await provide(new StaleDeployRobot(page));
  },
});
