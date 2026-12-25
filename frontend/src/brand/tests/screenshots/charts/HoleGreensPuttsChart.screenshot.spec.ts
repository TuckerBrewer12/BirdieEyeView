import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.describe("HoleGreensPuttsChart", () => {
  test.use({ viewport: { width: 820, height: 760 } });

  test("light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "HoleGreensPuttsChart", "hole-greens-putts-chart");
  });
});
