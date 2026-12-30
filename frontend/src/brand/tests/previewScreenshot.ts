import { test, type Page } from "@playwright/test";
import { BrandKitRobot } from "./BrandKit.robot";

export async function capturePreview(page: Page, name: string, file: string) {
  const kit = new BrandKitRobot(page);
  await kit.open(name);
  await kit.capture(file);
}

export async function capturePreviewLightAndDark(page: Page, name: string, file: string) {
  const kit = new BrandKitRobot(page);
  await kit.open(name);
  await kit.capture(`${file}.png`);
  await kit.switchToDark();
  await kit.capture(`${file}-dark.png`);
}

export function previewScreenshots(name: string, file: string) {
  test.describe(name, () => {
    test("light and dark", async ({ page }) => {
      await capturePreviewLightAndDark(page, name, file);
    });
  });
}

export async function captureFrameLightAndDark(page: Page, name: string, file: string) {
  const kit = new BrandKitRobot(page);
  await kit.openFrame(name);
  await kit.captureFrame(`${file}.png`);
  await kit.switchToDark();
  await kit.captureFrame(`${file}-dark.png`);
}
