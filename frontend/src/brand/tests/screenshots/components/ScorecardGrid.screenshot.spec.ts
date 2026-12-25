import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.describe("ScorecardGrid", () => {
  test.use({ viewport: { width: 960, height: 900 } });

  test("light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "ScorecardGrid", "scorecard-grid");
  });
});
