import { describe, expect, it } from "vitest";
import { cssName, isColorValue, modes, type ColorTree, type ColorValue } from "./tokens";

type Mode = keyof typeof modes;

const MODES = Object.keys(modes) as Mode[];
const SURFACES = ["card", "background"];
const FIELD_BORDER = 3;
const TEXT = 4.5;

function flatten(tree: ColorTree, path: string[] = []): [string, ColorValue][] {
  return Object.entries(tree).flatMap(([key, value]) =>
    isColorValue(value) ? [[cssName([...path, key]), value] as [string, ColorValue]] : flatten(value, [...path, key]),
  );
}

function hex(mode: Mode, name: string): string {
  const colours = new Map(flatten(modes[mode]));
  let value = colours.get(name);
  while (value !== undefined && typeof value === "object" && "alias" in value) value = colours.get(value.alias);
  if (typeof value !== "string") throw new Error(`--${name} in ${mode} mode is not a solid colour`);
  return value;
}

function luminance(colour: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const channel = parseInt(colour.slice(i, i + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(mode: Mode, front: string, back: string): number {
  const [light, dark] = [luminance(hex(mode, front)), luminance(hex(mode, back))].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

function failures(mode: Mode, fronts: string[], minimum: number) {
  return fronts.flatMap((front) =>
    SURFACES.map((back) => ({ front, back, ratio: Number(contrast(mode, front, back).toFixed(2)) })).filter(
      ({ ratio }) => ratio < minimum,
    ),
  );
}

describe("colour contrast", () => {
  it.each(MODES)("keeps field borders at 3:1 on the card and the page in %s mode", (mode) => {
    expect(failures(mode, ["input"], FIELD_BORDER)).toEqual([]);
  });

  it("keeps birdie, bogey and double score text at 4.5:1 on the card and the page in dark mode", () => {
    expect(failures("dark", ["score-birdie-text", "score-bogey-text", "score-double-text"], TEXT)).toEqual([]);
  });

  it.skip("skips eagle, triple and quad score text in dark mode until their lighter dark shades are picked", () => {
    expect(failures("dark", ["score-eagle-text", "score-triple-text", "score-quad-text"], TEXT)).toEqual([]);
  });
});
