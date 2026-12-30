import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { keepTrying, waitBeforeTry } from "./keepTrying";

describe("keepTrying", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("tries again until it works, then stops", async () => {
    const answers = [false, false, true];
    let tries = 0;
    keepTrying(async () => answers[tries++]);

    await vi.advanceTimersByTimeAsync(60_000);

    expect(tries).toBe(3);
  });

  it("counts a thrown error as a failed try", async () => {
    let tries = 0;
    keepTrying(async () => {
      tries += 1;
      if (tries === 1) throw new Error("no answer");
      return true;
    });

    await vi.advanceTimersByTimeAsync(60_000);

    expect(tries).toBe(2);
  });

  it("stops when told to, even during a try", async () => {
    let tries = 0;
    let fail = () => {};
    const stop = keepTrying(() => {
      tries += 1;
      return new Promise((resolve) => (fail = () => resolve(false)));
    });
    await vi.advanceTimersByTimeAsync(2_000);

    stop();
    fail();
    await vi.advanceTimersByTimeAsync(60_000);

    expect(tries).toBe(1);
  });

  it("waits longer between tries in a long outage, and spreads golfers out", () => {
    expect([0, 1, 2, 19].map((tries) => waitBeforeTry(tries, 0))).toEqual([1000, 2000, 3000, 3000]);
    expect(waitBeforeTry(20, 0)).toBe(10_000);
    expect(waitBeforeTry(20, 1)).toBe(13_000);
  });
});
