const ACCESS_TOKEN_KEY = "bev_access_token";
const MAY_HAVE_SESSION_KEY = "bev_may_have_session";
export const SIGNED_IN_KEYS = [ACCESS_TOKEN_KEY, MAY_HAVE_SESSION_KEY];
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

export function sessionTokenUserId(now: number = Date.now()): string | null {
  const payload = getSessionToken()?.split(".")[1];
  if (!payload) return null;
  try {
    const claims = JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/"))) as { sub?: unknown; exp?: unknown };
    const unexpired = typeof claims.exp === "number" && claims.exp * 1000 > now;
    return unexpired && typeof claims.sub === "string" ? claims.sub : null;
  } catch {
    return null;
  }
}

export function mayHaveSession(): boolean {
  return hasSessionToken() || storage?.getItem(MAY_HAVE_SESSION_KEY) === "1";
}

export function rememberSessionCheck(signedIn: boolean): void {
  try {
    if (signedIn) storage?.setItem(MAY_HAVE_SESSION_KEY, "1");
    else storage?.removeItem(MAY_HAVE_SESSION_KEY);
  } catch {
    return;
  }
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

export function withAuthHeaders(init: HeadersInit = {}): Headers {
  const headers = new Headers(init);
  const token = getSessionToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  return headers;
}
