import { apiUrl } from "./apiBase";

export const CHECK_EVERY_MS = 3500;

let waiting = 0;
let timer: ReturnType<typeof setInterval> | undefined;
let latestCheck: AbortController | undefined;

function checkConnections(): void {
  latestCheck?.abort();
  latestCheck = new AbortController();
  const { signal } = latestCheck;
  const url = apiUrl("/api/health");
  const connectionKinds: RequestCredentials[] = url.startsWith("/") ? ["include"] : ["include", "omit"];
  for (const credentials of connectionKinds) {
    fetch(url, { method: "HEAD", mode: "no-cors", cache: "no-store", credentials, signal }).catch(() => undefined);
  }
}

export function checkConnectionsUntilAnswered(method = "GET"): () => void {
  if (method === "POST") return () => undefined;
  waiting += 1;
  timer ??= setInterval(checkConnections, CHECK_EVERY_MS);
  return () => {
    waiting -= 1;
    if (waiting > 0) return;
    clearInterval(timer);
    timer = undefined;
    latestCheck?.abort();
  };
}
