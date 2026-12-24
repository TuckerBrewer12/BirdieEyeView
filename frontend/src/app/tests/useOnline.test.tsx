import { act, renderHook } from "@testing-library/react";
import { onlineManager } from "@tanstack/react-query";
import { afterEach, describe, expect, it } from "vitest";
import { useOnline } from "../useOnline";

afterEach(() => {
  onlineManager.setOnline(true);
});

describe("useOnline", () => {
  it("reads online while the connection is up", () => {
    const { result } = renderHook(() => useOnline());
    expect(result.current).toBe(true);
  });

  it("follows the query client's online state as it drops and comes back", () => {
    const { result } = renderHook(() => useOnline());
    act(() => onlineManager.setOnline(false));
    expect(result.current).toBe(false);
    act(() => onlineManager.setOnline(true));
    expect(result.current).toBe(true);
  });

  it("follows the browser's offline and online events", () => {
    const { result } = renderHook(() => useOnline());
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(result.current).toBe(false);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(result.current).toBe(true);
  });
});
