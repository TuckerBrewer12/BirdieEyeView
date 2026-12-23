import { describe, it, expect } from "vitest";
import { Round } from "@/domain";
import { halfMoonBayRound } from "@/testing/fixtures/roundDetails";
import { summaryFigures } from "../roundDetailModel";

const round = Round.detailFromDto(halfMoonBayRound);

function greens(gir: number | null) {
  return summaryFigures({ ...round, gir }).find((figure) => figure.label === "Greens");
}

describe("summaryFigures", () => {
  it("accents the greens hit, not the holes played", () => {
    expect(greens(6)).toEqual({ label: "Greens", value: "6", unit: `/${round.holesPlayed}`, accent: true });
  });

  it("leaves unknown greens plain", () => {
    expect(greens(null)).toEqual({ label: "Greens", value: "—", unit: undefined, accent: false });
  });
});
