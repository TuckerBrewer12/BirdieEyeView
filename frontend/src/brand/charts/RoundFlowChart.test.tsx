import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Round } from "@/domain";
import { halfMoonBayRound, nineHoleRound } from "@/testing/fixtures/roundDetails";
import { RoundFlowFigures } from "./RoundFlowChart";

function labels(container: HTMLElement): string[] {
  const figures = container.querySelector('[data-slot="round-flow-figures"]');
  return [...(figures?.children ?? [])].map((figure) => figure.textContent?.split(" ")[0] ?? "");
}

describe("RoundFlowFigures", () => {
  it("names Out, In and Total for an 18", () => {
    const { container } = render(<RoundFlowFigures round={Round.fromDto(halfMoonBayRound)} />);
    expect(labels(container)).toEqual(["Out", "In", "Total"]);
  });

  it("leaves out the nine a nine-hole round never played", () => {
    const { container } = render(<RoundFlowFigures round={Round.fromDto(nineHoleRound)} />);
    expect(labels(container)).toEqual(["Out", "Total"]);
  });
});
