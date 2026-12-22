import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { nineCard, scannedCard } from "@/testing/fixtures/scan";
import { configurePreferenceStorage } from "../devicePreferences";
import { PENDING_SCAN_KEEP_MS, forgetPendingScan, keepScanForSignIn, pendingScan } from "../pendingScan";

const eighteen = { scan: scannedCard, holes: 18 } as const;
const stored = new Map<string, string>();
const storage = {
  getItem: (key: string) => stored.get(key) ?? null,
  setItem: (key: string, value: string) => void stored.set(key, value),
  removeItem: (key: string) => void stored.delete(key),
};

describe("pendingScan", () => {
  beforeEach(() => configurePreferenceStorage(storage));
  afterEach(() => {
    stored.clear();
    configurePreferenceStorage(null);
  });

  it("keeps a scan from the landing page for the sign in that follows", () => {
    keepScanForSignIn(eighteen, 1_000);
    expect(pendingScan(2_000)).toEqual(eighteen);
    expect(pendingScan(3_000)).toEqual(eighteen);
  });

  it("keeps that nine holes were played", () => {
    keepScanForSignIn({ scan: nineCard, holes: 9 });
    expect(pendingScan()).toEqual({ scan: nineCard, holes: 9 });
  });

  it("takes a scan kept without its holes as an eighteen", () => {
    storage.setItem("pendingScan", JSON.stringify({ keptAt: Date.now(), scan: scannedCard }));
    expect(pendingScan()).toEqual(eighteen);
  });

  it("lets a scan go once it is forgotten", () => {
    keepScanForSignIn(eighteen);
    forgetPendingScan();
    expect(pendingScan()).toBeNull();
  });

  it("drops a scan kept longer than a day", () => {
    keepScanForSignIn(eighteen, 0);
    expect(pendingScan(PENDING_SCAN_KEEP_MS + 1)).toBeNull();
    expect(storage.getItem("pendingScan")).toBeNull();
  });

  it("drops whatever is kept that is not a scan", () => {
    storage.setItem("pendingScan", "{not json");
    expect(pendingScan()).toBeNull();
    storage.setItem("pendingScan", JSON.stringify({ keptAt: Date.now(), scan: { round: {} } }));
    expect(pendingScan()).toBeNull();
  });
});
