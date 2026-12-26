import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBrowserTab } from "@/testing/fakes/FakeBrowserTab";
import { reloadOnceForNewDeploy } from "./reloadOnceForNewDeploy";

const gone = new Error("Failed to fetch dynamically imported module");
const COOLDOWN_MS = 60_000;

let tab: FakeBrowserTab;

beforeEach(() => {
  tab = new FakeBrowserTab().install();
});

afterEach(() => {
  vi.useRealTimers();
  tab.restore();
});

describe("reloadOnceForNewDeploy", () => {
  it("reloads the tab and waits for it instead of settling", async () => {
    let settled = false;
    void reloadOnceForNewDeploy(gone).then(
      () => (settled = true),
      () => (settled = true),
    );
    await Promise.resolve();

    expect(tab.reloads).toBe(1);
    expect(settled).toBe(false);
  });

  it("gives the error back instead of reloading again within a minute", async () => {
    void reloadOnceForNewDeploy(gone);

    await expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    expect(tab.reloads).toBe(1);
  });

  it("reloads again once the minute is up", () => {
    vi.useFakeTimers();
    void reloadOnceForNewDeploy(gone);
    vi.advanceTimersByTime(COOLDOWN_MS + 1);
    void reloadOnceForNewDeploy(gone);

    expect(tab.reloads).toBe(2);
  });

  it("gives the error back when session storage cannot be read", async () => {
    tab.failStorage("read");

    await expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    expect(tab.reloads).toBe(0);
  });

  it("gives the error back when session storage cannot be written, so it cannot loop", async () => {
    tab.failStorage("write");

    await expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    await expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    expect(tab.reloads).toBe(0);
  });
});
