import { currentAppVersion } from "@/lib/apiBase";

const ACCESS_TOKEN_KEY = "bev_access_token";
const LEGACY_ACCESS_TOKEN_KEYS = ["scanscore_access_token"];

export interface TokenStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

let storage: TokenStorage | null = null;

export function configureSessionStorage(next: TokenStorage | null): void {
  storage = next;
}

function getSessionToken(): string | null {
  if (!storage) return null;
  const token = storage.getItem(ACCESS_TOKEN_KEY)?.trim() ?? "";
  return token || null;
}

export function hasSessionToken(): boolean {
  return getSessionToken() !== null;
}

export function setSessionToken(token: string | null): void {
  if (!storage) return;
  for (const key of LEGACY_ACCESS_TOKEN_KEYS) {
    storage.removeItem(key);
  }
  if (!token) {
    storage.removeItem(ACCESS_TOKEN_KEY);
    return;
  }
  storage.setItem(ACCESS_TOKEN_KEY, token);
}

export function withApiHeaders(init: HeadersInit = {}): Headers {
  const headers = new Headers(init);
  headers.set("X-App-Version", currentAppVersion());
  const token = getSessionToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return headers;
}
