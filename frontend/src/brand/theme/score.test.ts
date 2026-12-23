import { describe, expect, it } from "vitest";
import {
  SCORE_KEYS,
  scoreFillClass,
  scoreOnFillClass,
  scoreWashClass,
  toParFill,
  toParPillClass,
  toParTextClass,
} from "./score";

describe("toParTextClass", () => {
  it("splits under, even, and over par", () => {
    expect(toParTextClass(-1)).toBe("text-score-birdie");
    expect(toParTextClass(0)).toBe("text-muted-foreground");
    expect(toParTextClass(2)).toBe("text-score-bogey");
    expect(toParTextClass(null)).toBe("text-muted-foreground");
  });
});

describe("toParPillClass", () => {
  it("fills the pill with the scorecard's score colour", () => {
    expect(toParPillClass(-2)).toBe("bg-score-birdie-base text-score-birdie-on-base");
    expect(toParPillClass(0)).toBe("bg-score-par-base text-score-par-on-base");
    expect(toParPillClass(6)).toBe("bg-score-bogey-base text-score-bogey-on-base");
    expect(toParPillClass(null)).toBeNull();
  });
});

describe("scoreFillClass", () => {
  it("paints every score with its own base token", () => {
    for (const key of SCORE_KEYS) {
      expect(scoreFillClass(key)).toBe(`bg-score-${key}-base`);
    }
  });
});

describe("scoreOnFillClass", () => {
  it("names the text utility that reads on each score's fill", () => {
    for (const key of SCORE_KEYS) {
      expect(scoreOnFillClass(key)).toBe(`text-score-${key}-on-base`);
    }
  });
});

describe("scoreWashClass", () => {
  it("names each score's wash and the ink on it", () => {
    for (const key of SCORE_KEYS) {
      expect(scoreWashClass(key)).toBe(`bg-score-${key}-muted text-score-${key}-on-muted`);
    }
  });
});

describe("toParFill", () => {
  it("paints a round's to-par as par, eagle, birdie or bogey", () => {
    expect(toParFill(null)).toBe("var(--score-par-base)");
    expect(toParFill(0)).toBe("var(--score-par-base)");
    expect(toParFill(-2)).toBe("var(--score-eagle-base)");
    expect(toParFill(-1)).toBe("var(--score-birdie-base)");
    expect(toParFill(5)).toBe("var(--score-bogey-base)");
  });
});
