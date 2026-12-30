import { test } from "@playwright/test";
import { captureFrameLightAndDark } from "../../previewScreenshot";

test.use({ viewport: { width: 900, height: 840 } });

test.describe("ConfirmDialog", () => {
  test("light and dark", async ({ page }) => {
    await captureFrameLightAndDark(page, "ConfirmDialog", "confirm-dialog");
  });
});
