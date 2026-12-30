import { takeHeadStart } from "./takeHeadStart";
import { checkConnectionsUntilAnswered } from "./connectionCheck";

export function messageFrom(err: unknown, fallback: string): string {
  return err instanceof Error ? err.message : fallback;
}

export class HttpError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export class NoAnswerError extends Error {}

export function isServerAway(err: unknown): boolean {
  return err instanceof NoAnswerError || (err instanceof HttpError && [502, 503, 504].includes(err.status));
}

export function isMissingOrForbidden(err: unknown): boolean {
  return err instanceof HttpError && (err.status === 403 || err.status === 404);
}

export const USER_FACING_ERRORS = {
  request: "We couldn't complete your request. Please try again.",
  account: "We couldn't complete this account request. Please try again.",
  scan: "Couldn't read this card. Try a flatter, brighter photo.",
  saveRound: "We couldn't save this round. Please try again.",
  deleteRound: "We couldn't delete this round. Please try again.",
  reportNotSaved: "Your report wasn't saved. Please try again.",
  reportUnavailable: "Reporting isn't available yet. Your report wasn't saved.",
  tooManyReports: "Too many reports. Please try again later.",
} as const;

export async function fetchWithUserFacingError(
  input: RequestInfo | URL,
  init?: RequestInit,
  fallback: string = USER_FACING_ERRORS.request,
  safeToSendTwice: boolean = init?.method !== "POST",
): Promise<Response> {
  const stopChecking = safeToSendTwice ? checkConnectionsUntilAnswered() : undefined;
  try {
    return await (takeHeadStart(String(input), init) ?? fetch(input, init));
  } catch {
    throw new NoAnswerError(fallback);
  } finally {
    stopChecking?.();
  }
}

export async function getUserFacingError(
  response: Response,
  fallback: string = USER_FACING_ERRORS.request,
): Promise<string> {
  if (response.status >= 500) return fallback;

  try {
    const payload: unknown = await response.json();
    if (typeof payload !== "object" || payload === null || !("detail" in payload)) {
      return fallback;
    }

    const detail = (payload as { detail?: unknown }).detail;
    return typeof detail === "string" && detail.trim() ? detail : fallback;
  } catch {
    return fallback;
  }
}

export async function parseJsonResponse<T>(
  response: Response,
  fallback: string = USER_FACING_ERRORS.request,
): Promise<T> {
  try {
    return await response.json() as T;
  } catch {
    throw new Error(fallback);
  }
}
