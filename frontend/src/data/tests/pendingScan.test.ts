import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { scannedCard } from "@/testing/fixtures/scan";
import { configurePreferenceStorage } from "../devicePreferences";
import { PENDING_SCAN_KEEP_MS, forgetPendingScan, keepScanForSignIn, pendingScan } from "../pendingScan";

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
    keepScanForSignIn(scannedCard, 1_000);
    expect(pendingScan(2_000)).toEqual(scannedCard);
    expect(pendingScan(3_000)).toEqual(scannedCard);
  });

  it("lets a scan go once it is forgotten", () => {
    keepScanForSignIn(scannedCard);
    forgetPendingScan();
    expect(pendingScan()).toBeNull();
  });

  it("drops a scan kept longer than a day", () => {
    keepScanForSignIn(scannedCard, 0);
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
