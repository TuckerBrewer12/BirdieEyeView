import { existsSync } from "node:fs";
import path from "node:path";
import { defineConfig, devices, type ReporterDescription } from "@playwright/test";

const collectCoverage = process.env.VITE_COVERAGE === "true";

const preinstalledChromium = path.join(process.env.PLAYWRIGHT_BROWSERS_PATH ?? "", "chromium_headless_shell");
const browser = existsSync(preinstalledChromium) ? { executablePath: preinstalledChromium } : {};
const sameRasterOnEveryRunner = { ...browser, args: ["--disable-skia-runtime-opts", "--font-render-hinting=none"] };

const reporter: ReporterDescription[] = [process.env.CI ? ["github"] : ["list"]];
if (collectCoverage) {
  reporter.push([
    "monocart-reporter",
    {
      name: "UI test coverage",
      outputFile: "coverage/ui/index.html",
      coverage: {
        outputDir: "coverage/ui",
        reports: [["json", { file: "coverage-final.json" }], ["html", { subdir: "html" }], "console-summary"],
      },
    },
  ]);
}

export default defineConfig({
  testDir: "./src",
  snapshotPathTemplate: "{testDir}/{testFileDir}/{testFileName}-snapshots/{arg}{-projectName}{ext}",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 4 : undefined,
  reporter,
  timeout: 30_000,
  expect: {
    toHaveScreenshot: {
      animations: "disabled",
      maxDiffPixels: 100,
    },
  },
  use: {
    baseURL: "http://127.0.0.1:5174",
    timezoneId: "UTC",
    locale: "en-US",
    colorScheme: "light",
    trace: "on-first-retry",
    launchOptions: browser,
  },
  webServer: {
    command: "npm run serve:browser-tests",
    url: "http://127.0.0.1:5174",
    reuseExistingServer: false,
    timeout: 120_000,
  },
  projects: [
    {
      name: "desktop",
      testMatch: "**/*.screenshot.spec.ts",
      retries: process.env.CI ? 1 : 0,
      grepInvert: /@phone/,
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 720 },
        launchOptions: sameRasterOnEveryRunner,
      },
    },
    {
      name: "mobile",
      testMatch: "**/*.screenshot.spec.ts",
      retries: process.env.CI ? 1 : 0,
      testIgnore: ["**/brand/**", "**/tests/screenshots/**"],
      grepInvert: /@desktop/,
      use: {
        ...devices["iPhone 14"],
        browserName: "chromium",
        launchOptions: sameRasterOnEveryRunner,
      },
    },
    {
      name: "demo-tour",
      testMatch: "**/*.capture.spec.ts",
      snapshotPathTemplate: "{testDir}/../public/demo-tour/{arg}{ext}",
      use: { ...devices["Desktop Chrome"] },
    },
    {
      name: "ui",
      testMatch: "**/*.ui.spec.ts",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1280, height: 720 },
      },
    },
  ],
});
