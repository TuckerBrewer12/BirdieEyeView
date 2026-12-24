import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { TickerNumber } from "./TickerNumber";

const digits = (container: HTMLElement) =>
  [...container.querySelectorAll("[data-slot=ticker-digit]")].map((digit) => digit.getAttribute("data-digit"));

describe("TickerNumber", () => {
  it("rolls the same digit columns to the new number", () => {
    const { container, rerender } = render(<TickerNumber value={1284} />);
    expect(digits(container)).toEqual(["1", "2", "8", "4"]);
    const ones = container.querySelector("[data-slot=ticker-digit][data-digit='4']");

    rerender(<TickerNumber value={1285} />);
    expect(digits(container)).toEqual(["1", "2", "8", "5"]);
    expect(ones).toHaveAttribute("data-digit", "5");
    expect(screen.getByText("1,285")).toBeInTheDocument();
  });
});
