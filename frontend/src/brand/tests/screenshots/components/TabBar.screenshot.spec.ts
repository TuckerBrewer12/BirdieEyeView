import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.describe("TabBar", () => {
  test.use({ viewport: { width: 760, height: 190 } });

  test("light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "TabBar", "tab-bar");
  });
});
