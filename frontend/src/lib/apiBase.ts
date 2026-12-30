function normalizeApiBaseUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";

  if (!/^https?:\/\//i.test(trimmed)) {
    const hostOnly = /^[a-z0-9.-]+(?::\d+)?$/i.test(trimmed);
    if (hostOnly) {
      const isLocal = /^(localhost|127\.0\.0\.1|::1)(:\d+)?$/i.test(trimmed);
      return `${isLocal ? "http" : "https"}://${trimmed}`.replace(/\/+$/, "");
    }
  }

  return trimmed.replace(/\/+$/, "");
}

let apiBaseUrl = "";

export function configureApiBaseUrl(raw: string | undefined): void {
  apiBaseUrl = normalizeApiBaseUrl(raw?.trim() ?? "");
}

export function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return apiBaseUrl ? `${apiBaseUrl}${normalizedPath}` : normalizedPath;
}

export function apiCredentials(headers: Headers): "omit" | "include" {
  return apiBaseUrl && headers.has("Authorization") ? "omit" : "include";
}
