import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.describe("ScorecardTable", () => {
  test.use({ viewport: { width: 960, height: 1500 } });

  test("light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "ScorecardTable", "scorecard-table");
  });
});
