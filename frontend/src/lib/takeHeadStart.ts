import type { HeadStart } from "./headStart";

declare global {
  interface Window {
    __headStart?: HeadStart;
  }
}

const FRESH_FOR_MS = 30_000;

export function takeHeadStart(url: string, init: RequestInit = {}): Promise<Response> | undefined {
  const started = window.__headStart;
  if (!started) return undefined;
  const usable =
    (init.method ?? "GET") === "GET" &&
    new Headers(init.headers).get("Authorization") === started.authorization &&
    Date.now() - started.startedAt < FRESH_FOR_MS;
  if (!usable) {
    delete window.__headStart;
    return undefined;
  }
  const reply = started.replies.get(url);
  started.replies.delete(url);
  return reply?.catch(() => fetch(url, init));
}
