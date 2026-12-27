export const FAILURE_CATEGORIES = [
  "unreadable_scores",
  "invalid_upload",
  "service_unavailable",
  "extraction_failed",
  "http_error",
  "network_error",
  "invalid_response",
] as const;

export const FAILURE_STAGES = ["upload", "ocr", "parse", "assembly", "unknown"] as const;

export const FAILURE_REASONS = [
  "PLAYER_NAME_NOT_FOUND",
  "DIFFERENT_NAME_ON_SCORES",
  "UNEVEN_NINES",
  "HOLE_NUMBERS_NOT_FOUND",
  "TOO_MANY_HOLES",
  "TWO_FRONT_NINES",
  "TWO_BACK_NINES",
  "GOLFERS_DONT_MATCH",
  "HOLE_NOT_READ",
  "HOLES_NOT_READ",
  "UNREADABLE_SCORE_ROWS",
  "SEVERAL_PLAYERS_ENTER_NAME",
  "OCR_TEXT_TOO_LONG",
] as const;

export type FailureCategory = (typeof FAILURE_CATEGORIES)[number];
export type FailureStage = (typeof FAILURE_STAGES)[number];
export type FailureReason = (typeof FAILURE_REASONS)[number];

export type PhotoNumber = 1 | 2;

export interface ScanFailure {
  category: FailureCategory;
  stage: FailureStage;
  http_status: number | null;
  reason?: FailureReason;
  holes?: readonly number[];
  photos?: readonly PhotoNumber[];
}

export interface PhotoFailure {
  readonly photo: PhotoNumber;
  readonly message: string;
  readonly about: "photo" | "pair" | "card";
  readonly failure: ScanFailure;
}

export interface FailedScanAttempt {
  readonly image: Blob;
  readonly extension: string;
  readonly failure: Readonly<ScanFailure>;
  readonly retryKey: string;
}

export type ScanReportStatus = "idle" | "sending" | "sent" | "failed";

export function isFailureCategory(value: unknown): value is FailureCategory {
  return FAILURE_CATEGORIES.some((category) => category === value);
}

export function isFailureStage(value: unknown): value is FailureStage {
  return FAILURE_STAGES.some((stage) => stage === value);
}

export function isFailureReason(value: unknown): value is FailureReason {
  return FAILURE_REASONS.some((reason) => reason === value);
}
