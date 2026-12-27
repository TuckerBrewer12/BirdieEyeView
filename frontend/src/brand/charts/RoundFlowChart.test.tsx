import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { scoreMarkFill } from "@/brand/theme";
import { Round } from "@/domain";
import { halfMoonBayRound, nineHoleRound, overParRound } from "@/testing/fixtures/roundDetails";
import { RoundFlowChart, RoundFlowFigures } from "./RoundFlowChart";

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

describe("RoundFlowChart", () => {
  it("draws each hole's rise in its score colour and leaves pars flat", () => {
    const round = Round.fromDto(overParRound);
    const { container } = render(<RoundFlowChart round={round} />);
    const risers = [...container.querySelectorAll("[data-slot=round-flow-risers] line")];
    const moved = round.holes.filter((hole) => hole.kind != null && hole.kind !== "par");

    expect(risers).toHaveLength(moved.length);
    expect(risers.map((riser) => riser.getAttribute("data-kind"))).toEqual(moved.map((hole) => hole.kind));
    expect(risers.map((riser) => riser.getAttribute("stroke"))).toEqual(moved.map((hole) => scoreMarkFill(hole.kind!)));
    expect(risers.some((riser) => riser.getAttribute("data-kind") === "par")).toBe(false);
  });
});
