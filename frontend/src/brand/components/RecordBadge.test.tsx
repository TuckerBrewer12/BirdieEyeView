import { fireEvent, render, screen } from "@testing-library/react";
import { Flag } from "lucide-react";
import { describe, expect, it } from "vitest";
import { RecordBadge } from "./RecordBadge";

describe("RecordBadge", () => {
  it("is a quiet mark when it has nothing more to say", () => {
    const { container } = render(<RecordBadge icon={Flag} tone="good" label="Lowest score" />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(container.querySelector("[data-slot=record-badge]")?.getAttribute("data-tone")).toBe("good");
  });

  it("opens its detail when tapped", async () => {
    render(<RecordBadge icon={Flag} tone="bad" label="Most putts" detail="36 putts, the most in any of your rounds." />);
    fireEvent.click(screen.getByRole("button", { name: "Most putts" }));
    expect(await screen.findByText("36 putts, the most in any of your rounds.")).toBeTruthy();
  });
});
