import { describe, expect, it } from "vitest";
import { Round } from "@/domain/round";
import { storedRounds } from "@/testing/fixtures/rounds";
import { roundResponse } from "@/testing/fakes/roundResponses";
import { handicapAfterFigure, summaryFigures } from "../roundDetailModel";

function netLabel(courseHandicap: number | null): string | undefined {
  const round = Round.detailFromDto(roundResponse(storedRounds[0]!));
  return summaryFigures({ ...round, courseHandicap })[0]?.label;
}

describe("handicapAfterFigure", () => {
  it("reads a lowered index as a good move down", () => {
    expect(handicapAfterFigure({ index: 12.4, change: -0.3 })).toEqual({
      index: "12.4",
      direction: "down",
      amount: "0.3",
      verdict: "good",
    });
  });

  it("reads a raised index as a bad move up", () => {
    expect(handicapAfterFigure({ index: 13, change: 0.3 })).toEqual({
      index: "13.0",
      direction: "up",
      amount: "0.3",
      verdict: "bad",
    });
  });

  it("shows no move when the round left the index where it was", () => {
    expect(handicapAfterFigure({ index: 12.7, change: 0 })).toMatchObject({ index: "12.7", direction: null, amount: "" });
    expect(handicapAfterFigure({ index: 12.7, change: null })).toMatchObject({ direction: null });
  });
});

describe("summaryFigures", () => {
  it("writes a plus handicap with a plus sign", () => {
    expect(netLabel(-2)).toBe("Net · hcp +2");
    expect(netLabel(12)).toBe("Net · hcp 12");
    expect(netLabel(0)).toBe("Net · hcp 0");
    expect(netLabel(null)).toBe("Net");
  });
});
