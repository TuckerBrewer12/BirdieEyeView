import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { nineCard, scannedCard, shotsCard } from "@/testing/fixtures/scan";
import { configurePreferenceStorage } from "../devicePreferences";
import { PENDING_SCAN_KEEP_MS, forgetPendingScan, keepScanForSignIn, pendingScan } from "../pendingScan";

const eighteen = { scan: scannedCard, holes: 18, rows: ["score", "putts"] } as const;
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
    keepScanForSignIn({ scan: nineCard, holes: 9, rows: ["score", "putts"] });
    expect(pendingScan()).toEqual({ scan: nineCard, holes: 9, rows: ["score", "putts"] });
  });

  it("keeps the rows the golfer said the card records, even ones the scan has no value in", () => {
    keepScanForSignIn({ scan: scannedCard, holes: 18, rows: ["score", "putts", "shots"] });
    expect(pendingScan()?.rows).toEqual(["score", "putts", "shots"]);
  });

  it("takes a scan kept without its rows as having the rows it has values in", () => {
    storage.setItem("pendingScan", JSON.stringify({ keptAt: Date.now(), scan: shotsCard, holes: 18 }));
    expect(pendingScan()?.rows).toEqual(["score", "putts", "shots"]);
    storage.setItem("pendingScan", JSON.stringify({ keptAt: Date.now(), scan: scannedCard }));
    expect(pendingScan()?.rows).toEqual(["score", "putts"]);
  });

  it("takes rows that can't be read as no rows were kept, and does not fail", () => {
    for (const rows of ["putts", 7, {}, ["putts", "elbow"], [null]]) {
      storage.setItem("pendingScan", JSON.stringify({ keptAt: Date.now(), scan: shotsCard, holes: 18, rows }));
      expect(pendingScan()).toEqual({ scan: shotsCard, holes: 18, rows: ["score", "putts", "shots"] });
    }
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
