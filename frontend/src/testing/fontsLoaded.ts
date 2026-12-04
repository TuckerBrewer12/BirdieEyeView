import type { Page } from "@playwright/test";

// document.fonts.ready can resolve before a swapped Google font weight is first used.
export async function fontsLoaded(page: Page): Promise<void> {
  await page.evaluate(async () => {
    const faces: Promise<unknown>[] = [];
    document.fonts.forEach((face) => faces.push(face.load().catch(() => undefined)));
    await Promise.all(faces);
    await document.fonts.ready;
  });
}
