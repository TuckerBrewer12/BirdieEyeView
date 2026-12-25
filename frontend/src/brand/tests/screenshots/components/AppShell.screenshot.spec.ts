import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.describe("AppShell", () => {
  test("wide, with the side rail, light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "AppShell", "app-shell");
  });

  test.describe("on a phone", () => {
    test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

    test("with the tab bar, light and dark", async ({ page }) => {
      await captureFrameLightAndDark(page, "AppShell", "app-shell-phone");
    });
  });
});
