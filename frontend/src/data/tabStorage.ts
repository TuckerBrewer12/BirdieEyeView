import type { PreferenceStorage } from "./devicePreferences";

let storage: PreferenceStorage | null = null;

export function configureTabStorage(next: PreferenceStorage | null): void {
  storage = next;
}

export function readTabValue(key: string): unknown {
  try {
    return JSON.parse(storage?.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

export function forgetTabValue(key: string): void {
  try {
    storage?.removeItem(key);
  } catch {
    return;
  }
}

export function writeTabValue(key: string, value: unknown): void {
  try {
    storage?.setItem(key, JSON.stringify(value));
  } catch {
    forgetTabValue(key);
  }
}
