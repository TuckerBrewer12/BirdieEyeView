import { test } from "@playwright/test";
import { captureFrameLightAndDark, capturePreviewLightAndDark } from "../../previewScreenshot";

test.describe("RoundFlowChart", () => {
  test.describe("wide", () => {
    test.use({ viewport: { width: 820, height: 420 } });

    test("light and dark", async ({ page }) => {
      await captureFrameLightAndDark(page, "RoundFlowChart", "round-flow-chart");
    });
  });

  test("scrolled, light and dark", async ({ page }) => {
    await capturePreviewLightAndDark(page, "RoundFlowChartScrolled", "round-flow-chart-scrolled");
  });
});
