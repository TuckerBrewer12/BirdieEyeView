import { type Locator, type Page, type Route } from "@playwright/test";
import { test as base, expect } from "../../testing/playwright";
import { FakeSession } from "../../testing/fakes/FakeSession";
import { FakeBackend, type FakeBackendSeed } from "../../testing/fakes/FakeBackend";
import { storedRounds } from "../../testing/fixtures/rounds";
import { sessionTokenFor } from "../../testing/sessionTokens";
import { switchToDark } from "../../testing/theme";
import { captureOptions, readyForCapture } from "../../testing/fullPageCapture";

const badGateway = (route: Route) => route.fulfill({ status: 502, json: {} });

export class AppShellRobot {
  private readonly page: Page;
  private readonly asked: string[] = [];
  backend: FakeBackend | null = null;

  constructor(page: Page) {
    this.page = page;
  }

  private nav(): Locator {
    return this.page.getByRole("navigation", { name: "Main" });
  }

  private menu(): Locator {
    return this.page.locator("[data-slot=bottom-nav-menu]");
  }

  private moreTab(): Locator {
    return this.nav().getByRole("button", { name: "More", exact: true });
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

  async open(path = "/rounds", seed: FakeBackendSeed = {}): Promise<this> {
    await this.page.emulateMedia({ reducedMotion: "reduce" });
    this.backend = await FakeSession.install(this.page, { rounds: storedRounds, ...seed });
    await this.page.goto(path);
    await this.page.evaluate(() => document.fonts.ready.then(() => undefined));
    await expect(this.nav()).toBeVisible();
    return this;
  }

  async seesFetched(path: string): Promise<this> {
    const fetched = () => performance.getEntriesByType("resource").map(({ name }) => new URL(name).pathname);
    await expect.poll(() => this.page.evaluate(fetched)).toContain(path);
    return this;
  }

  async openWithClock(path: string): Promise<this> {
    await this.page.clock.install();
    return this.open(path);
  }

  async settles(): Promise<this> {
    await this.page.clock.runFor(10_000);
    return this;
  }

  async hoursPass(hours: number): Promise<this> {
    await this.page.clock.fastForward(hours * 60 * 60_000);
    return this;
  }

  async roundsStopLoading(): Promise<this> {
    if (this.backend) this.backend.store.roundsError = "Rounds are down.";
    return this;
  }

  async doesNotSeeText(text: string): Promise<this> {
    await expect(this.page.locator("main").getByText(text)).toHaveCount(0);
    return this;
  }

  async hasStoredSession(userId: string): Promise<this> {
    await this.page.addInitScript((token) => localStorage.setItem("bev_access_token", token), sessionTokenFor(userId));
    this.page.on("request", (request) => {
      const { pathname, search } = new URL(request.url());
      if (pathname.startsWith("/api/")) this.asked.push(pathname + search);
    });
    return this;
  }

  async seesRounds(): Promise<this> {
    await expect(this.page.locator('[data-slot="round-preview"]').first()).toBeVisible();
    return this;
  }

  askedFirst(...urls: string[]): this {
    expect(this.asked.slice(0, urls.length)).toEqual(urls);
    return this;
  }

  askedOnce(url: string): this {
    expect(this.asked.filter((asked) => asked === url)).toHaveLength(1);
    return this;
  }

  async tapNav(label: string): Promise<this> {
    await this.nav().getByRole("link", { name: label, exact: true }).click();
    return this;
  }

  async openMore(): Promise<this> {
    await this.moreTab().click();
    await expect(this.menu()).toBeVisible();
    return this;
  }

  async tapMenuItem(label: string): Promise<this> {
    await this.menu().getByRole("link", { name: label, exact: true }).click();
    return this;
  }

  async tapOutsideMenu(): Promise<this> {
    await this.page.locator('[data-slot="sheet-overlay"]').click({ position: { x: 8, y: 8 } });
    return this;
  }

  async seesMenuCount(label: string, count: number): Promise<this> {
    await expect(this.menu().getByRole("link", { name: `${label}, ${count} new`, exact: true })).toBeVisible();
    return this;
  }

  async seesMenuGolfer(name: string): Promise<this> {
    await expect(this.menu().getByText(name, { exact: true })).toBeVisible();
    return this;
  }

  async closeMenuWithEscape(): Promise<this> {
    await this.page.keyboard.press("Escape");
    return this;
  }

  async signOut(): Promise<this> {
    const account = this.page.locator("[data-slot=side-nav]");
    if (await account.isVisible()) {
      await account.getByText(/@example\.com$/).hover();
      await account.getByRole("button", { name: "Sign out" }).click();
    } else {
      await this.openMore();
      await this.tapMenuItem("Settings");
      await this.page.locator("main").getByRole("button", { name: "Sign out" }).click();
    }
    return this;
  }

  async isAt(path: string): Promise<this> {
    await expect(this.page).toHaveURL(new RegExp(`${path.replace(/\//g, "\\/")}$`));
    return this;
  }

  async seesCurrent(label: string): Promise<this> {
    await expect(this.nav().getByRole("link", { name: label, exact: true })).toHaveAttribute(
      "aria-current",
      "page",
    );
    return this;
  }

  async seesMoreLit(): Promise<this> {
    await expect(this.moreTab()).toHaveAttribute("data-active", "");
    return this;
  }

  async seesMenuClosed(): Promise<this> {
    await expect(this.menu()).toBeHidden();
    return this;
  }

  async visitIsKept(): Promise<this> {
    await this.page.evaluate((token) => {
      localStorage.setItem("bev_access_token", token);
      window.dispatchEvent(new Event("focus"));
    }, sessionTokenFor("user-1"));
    await expect
      .poll(() => this.page.evaluate(() => localStorage.getItem("bev_last_visit") ?? ""))
      .toContain("round-1");
    return this;
  }

  async serverRecovers(): Promise<this> {
    await this.page.unroute("**/api/**", badGateway);
    return this;
  }

  async connectionIsLostWhileAway(): Promise<this> {
    await this.page.addInitScript(() => Object.defineProperty(navigator, "onLine", { get: () => false }));
    await this.page.route("**/api/**", (route) => route.abort());
    return this;
  }

  async reopen(): Promise<this> {
    await this.page.reload();
    return this;
  }

  async reopenAnHourLaterWithTheServerFailing(): Promise<this> {
    await this.page.route("**/api/**", badGateway);
    await this.page.clock.install({ time: Date.now() + 60 * 60_000 });
    await this.page.reload();
    return this;
  }

  async seesLastVisitNotice(): Promise<this> {
    await this.page.clock.fastForward(9000);
    await expect(this.offlineBar()).toHaveText("Not refreshed yet. Figures are from your last visit.");
    return this;
  }

  async seesRound(course: string): Promise<this> {
    await expect(this.page.locator("main").getByText(course).first()).toBeVisible();
    return this;
  }

  async sessionRunsOut(): Promise<this> {
    if (this.backend) this.backend.signedOut = true;
    await this.page.evaluate(() => window.dispatchEvent(new Event("focus")));
    return this;
  }

  async seesSignIn(): Promise<this> {
    await expect(this.page).toHaveURL(/\/login$/);
    await expect(this.page.getByRole("heading", { level: 1, name: "Sign in" })).toBeVisible();
    await expect(this.nav()).toHaveCount(0);
    return this;
  }

  async signInAgain(): Promise<this> {
    await this.page.getByLabel("Email", { exact: true }).fill("test@example.com");
    await this.page.getByLabel("Password", { exact: true }).fill("password");
    await this.page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(this.nav()).toBeVisible();
    return this;
  }

  async seesLandingPage(): Promise<this> {
    await expect(this.page).toHaveURL(/\/$/);
    await expect(this.nav()).toHaveCount(0);
    return this;
  }

  async seesSignedOut(): Promise<this> {
    await this.seesLandingPage();
    expect(this.backend?.signedOut).toBe(true);
    return this;
  }

  private offlineBar(): Locator {
    return this.page.locator("[data-slot=offline-bar]");
  }

  async goesOffline(): Promise<this> {
    await this.page.context().setOffline(true);
    return this;
  }

  async comesBackOnline(): Promise<this> {
    await this.page.context().setOffline(false);
    return this;
  }

  async seesText(text: string): Promise<this> {
    await expect(this.page.locator("main").getByText(text).first()).toBeVisible();
    return this;
  }

  async seesOfflineBar(): Promise<this> {
    await expect(this.offlineBar()).toBeVisible();
    await expect(this.offlineBar()).toHaveText("You’re offline. Saves wait until you’re back online.");
    await expect(this.offlineBar()).toHaveRole("status");
    return this;
  }

  async doesNotSeeOfflineBar(): Promise<this> {
    await expect(this.offlineBar()).toHaveCount(0);
    return this;
  }

  async seesPageHeaderBelowOfflineBar(): Promise<this> {
    const bar = await this.offlineBar().boundingBox();
    const header = await this.page.locator("[data-slot=page-header]").boundingBox();
    expect(header?.y ?? 0).toBeGreaterThanOrEqual((bar?.y ?? 0) + (bar?.height ?? Infinity) - 1);
    return this;
  }

  async capture(name: string): Promise<this> {
    await readyForCapture(this.page);
    await expect(this.page).toHaveScreenshot(name, captureOptions());
    return this;
  }
}

export const test = base.extend<{ shell: AppShellRobot }>({
  shell: async ({ page }, provide) => {
    await provide(new AppShellRobot(page));
  },
});
