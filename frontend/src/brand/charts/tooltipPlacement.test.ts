import { describe, expect, it } from "vitest";
import { placeTooltip } from "./tooltipPlacement";

const box = { width: 400, height: 200 };
const tip = { width: 120, height: 60 };

describe("placeTooltip", () => {
  it("sits above and to the right of the point when both fit", () => {
    expect(placeTooltip(box, tip, { x: 0.25, y: 0.5 }, 12)).toEqual({ left: 112, top: 40 });
  });

  it("goes below when there is no room above", () => {
    expect(placeTooltip(box, tip, { x: 0.25, y: 0.1 }, 12)).toEqual({ left: 112, top: 20 });
  });

  it("goes left when there is no room on the right", () => {
    expect(placeTooltip(box, tip, { x: 0.9, y: 0.5 }, 12)).toEqual({ left: 228, top: 40 });
  });

  it("never leaves the box", () => {
    const wide = { width: 380, height: 190 };
    expect(placeTooltip(box, wide, { x: 0.5, y: 0.5 }, 12)).toEqual({ left: 0, top: 10 });
  });

  it("stays at the top when the point has no height", () => {
    expect(placeTooltip(box, tip, { x: 0.25 }, 12)).toEqual({ left: 112, top: 0 });
  });
});
