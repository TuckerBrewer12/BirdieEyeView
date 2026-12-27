import { type Locator } from "@playwright/test";
import { expect } from "./playwright";

export async function seenInFull(container: Locator, text: string): Promise<void> {
  const cut = await container.evaluate((element, words) => {
    const range = document.createRange();
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const holding = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (node.textContent?.includes(words)) holding.push(node);
    }
    if (holding.length === 0) return "not in one piece of text";
    range.selectNodeContents(holding[0]);
    const lines = [...range.getClientRects()];
    for (let box: Element | null = holding[0].parentElement; box; box = box.parentElement) {
      const { overflowX, overflowY } = getComputedStyle(box);
      if (overflowX === "visible" && overflowY === "visible") continue;
      const { left, right, bottom } = box.getBoundingClientRect();
      const scrolls = /auto|scroll/.test(overflowY) || box === document.documentElement || box === document.body;
      if (lines.some((line) => line.left < left - 1 || line.right > right + 1 || (!scrolls && line.bottom > bottom + 1))) {
        return `cut off by ${box.tagName} ${box.className}`;
      }
    }
    return lines.some((line) => line.left < 0 || line.right > innerWidth) ? "runs off the screen" : null;
  }, text);
  expect(cut).toBeNull();
}
