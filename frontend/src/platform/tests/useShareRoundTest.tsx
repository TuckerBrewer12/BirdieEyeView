import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { useShareRound } from "../useShareRound";

type Draw = NonNullable<Parameters<typeof useShareRound>[0]>;

const page = document.documentElement;

describe("useShareRound", () => {
  afterEach(() => page.removeAttribute("style"));

  it("draws with the fonts the page has, copying only styles the picture can show", async () => {
    page.setAttribute(
      "style",
      "font-size: 16px; margin-left: 1px; margin-inline-start: 1px; animation-name: spin; scroll-margin-top: 1px; --primary: green; --sidebar: grey",
    );
    const asked: Parameters<Draw>[1][] = [];
    const draw: Draw = async (_card, options) => {
      asked.push(options);
      throw new DOMException("The golfer closed the share sheet", "AbortError");
    };
    const { result } = renderHook(() => useShareRound(draw));
    result.current.cardRef.current = document.createElement("div");

    await act(() => result.current.share({ title: "Round", text: "67", fileName: "round.png" }));

    const { includeStyleProperties, ...options } = asked[0]!;
    expect(options).toEqual({ pixelRatio: 2 });
    expect(includeStyleProperties).toEqual(expect.arrayContaining(["font-size", "margin-left", "--primary"]));
    expect(includeStyleProperties?.filter((name) => /inline|animation|scroll|--sidebar/.test(name))).toEqual([]);
    expect(result.current.sharing).toBe(false);
  });
});
