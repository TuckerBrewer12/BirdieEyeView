import type { ScanDto } from "@/types/api";
import { forgetPreference, readPreference, writePreference } from "./devicePreferences";

const PENDING_SCAN_KEY = "pendingScan";
export const PENDING_SCAN_KEEP_MS = 24 * 60 * 60 * 1000;

interface StoredScan {
  keptAt: number;
  scan: ScanDto;
}

function isStoredScan(value: unknown): value is StoredScan {
  if (typeof value !== "object" || value === null) return false;
  const { keptAt, scan } = value as Partial<StoredScan>;
  return typeof keptAt === "number" && typeof scan === "object" && scan !== null && Array.isArray(scan.round?.hole_scores);
}

export function keepScanForSignIn(scan: ScanDto, now: number = Date.now()): void {
  writePreference(PENDING_SCAN_KEY, JSON.stringify({ keptAt: now, scan } satisfies StoredScan));
}

export function forgetPendingScan(): void {
  forgetPreference(PENDING_SCAN_KEY);
}

export function pendingScan(now: number = Date.now()): ScanDto | null {
  const raw = readPreference(PENDING_SCAN_KEY);
  if (raw === null) return null;
  let stored: unknown;
  try {
    stored = JSON.parse(raw);
  } catch {
    stored = null;
  }
  if (!isStoredScan(stored) || now - stored.keptAt > PENDING_SCAN_KEEP_MS) {
    forgetPendingScan();
    return null;
  }
  return stored.scan;
}
