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

    await vi.waitFor(() => expect(tab.reloads).toBe(1));
    expect(settled).toBe(false);
  });

  it("gives the error back instead of reloading again within a minute", async () => {
    void reloadOnceForNewDeploy(gone);

    await expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    await vi.waitFor(() => expect(tab.reloads).toBe(1));
  });

  it("reloads again once the minute is up", async () => {
    vi.useFakeTimers();
    void reloadOnceForNewDeploy(gone);
    await vi.advanceTimersByTimeAsync(COOLDOWN_MS + 1);
    void reloadOnceForNewDeploy(gone);
    await vi.advanceTimersByTimeAsync(0);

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

  it("waits for the site to answer before reloading, so nobody lands on a browser error page", async () => {
    vi.useFakeTimers();
    tab.siteIsUp = false;
    void reloadOnceForNewDeploy(gone);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(tab.reloads).toBe(0);

    tab.siteIsUp = true;
    await vi.advanceTimersByTimeAsync(4_000);
    expect(tab.reloads).toBe(1);

    await vi.advanceTimersByTimeAsync(COOLDOWN_MS);
    expect(tab.reloads).toBe(1);
  });

  it("never reloads another page the golfer has moved on to", async () => {
    vi.useFakeTimers();
    tab.siteIsUp = false;
    const page = expect(reloadOnceForNewDeploy(gone)).rejects.toBe(gone);
    await vi.advanceTimersByTimeAsync(1_000);

    tab.location.pathname = "/scan";
    tab.siteIsUp = true;
    await vi.advanceTimersByTimeAsync(COOLDOWN_MS);

    await page;
    expect(tab.reloads).toBe(0);
  });
});
