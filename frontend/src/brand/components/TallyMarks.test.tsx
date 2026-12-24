import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TallyMarks } from "./TallyMarks";

describe("TallyMarks", () => {
  it("draws one mark per try, in order, five to a group", () => {
    const { container } = render(<TallyMarks marks={[true, true, false, true, true, false]} />);
    const marks = [...container.querySelectorAll("[data-slot=tally-mark]")];
    expect(marks.map((mark) => mark.getAttribute("data-worked"))).toEqual(["true", "true", "false", "true", "true", "false"]);
    expect([...container.querySelectorAll("svg")].map((group) => group.childElementCount)).toEqual([5, 1]);
  });

  it("says how many worked and failed", () => {
    render(<TallyMarks marks={[true, false, true]} />);
    expect(screen.getByRole("img", { name: "2 worked, 1 failed" })).toBeVisible();
  });
});
