import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { scoreMarkFill } from "@/brand/theme";
import { Round } from "@/domain";
import { overParRound } from "@/testing/fixtures/roundDetails";
import { RoundFlowChart } from "./RoundFlowChart";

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
