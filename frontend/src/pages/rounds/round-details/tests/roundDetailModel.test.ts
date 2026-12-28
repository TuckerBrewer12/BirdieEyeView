import { describe, expect, it } from "vitest";
import { Round } from "@/domain/round";
import { storedRounds } from "@/testing/fixtures/rounds";
import { roundResponse } from "@/testing/fakes/roundResponses";
import { summaryFigures } from "../roundDetailModel";

function netLabel(courseHandicap: number | null): string | undefined {
  const round = Round.detailFromDto(roundResponse(storedRounds[0]!));
  return summaryFigures({ ...round, courseHandicap })[0]?.label;
}

describe("summaryFigures", () => {
  it("writes a plus handicap with a plus sign", () => {
    expect(netLabel(-2)).toBe("Net · hcp +2");
    expect(netLabel(12)).toBe("Net · hcp 12");
    expect(netLabel(0)).toBe("Net · hcp 0");
    expect(netLabel(null)).toBe("Net");
  });
});
