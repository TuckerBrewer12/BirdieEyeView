import {
  isFailureCategory,
  isFailureReason,
  isFailureStage,
  type FailedScanAttempt,
  type ScanFailure,
} from "@/domain/scanReport";
import type { ScanPlayerChoiceDto, ScanPlayerOptionDto } from "@/types/api";

export class ScanFailedError extends Error {
  readonly failure: ScanFailure;
  readonly players: readonly ScanPlayerOptionDto[];

  constructor(message: string, failure: ScanFailure, players: readonly ScanPlayerOptionDto[] = []) {
    super(message);
    this.name = "ScanFailedError";
    this.failure = failure;
    this.players = players;
  }
}

function isPlayerChoice(payload: unknown): payload is ScanPlayerChoiceDto {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "code" in payload &&
    payload.code === "choose_player" &&
    "players" in payload &&
    Array.isArray(payload.players)
  );
}

export async function readPlayerChoice(response: Response): Promise<ScanPlayerOptionDto[]> {
  try {
    const payload: unknown = await response.clone().json();
    return isPlayerChoice(payload) ? payload.players : [];
  } catch {
    return [];
  }
}

function reasonOf(failure: object): Pick<ScanFailure, "reason" | "holes"> {
  if (!("reason" in failure) || !isFailureReason(failure.reason)) return {};
  const holes: unknown[] = "holes" in failure && Array.isArray(failure.holes) ? failure.holes : [];
  return { reason: failure.reason, holes: holes.filter((hole) => typeof hole === "number") };
}

export async function readScanFailure(response: Response): Promise<ScanFailure> {
  const fallback: ScanFailure = { category: "http_error", stage: "unknown", http_status: response.status };
  try {
    const payload: unknown = await response.clone().json();
    const failure = typeof payload === "object" && payload !== null && "failure" in payload ? payload.failure : null;
    if (typeof failure !== "object" || failure === null || !("category" in failure)) return fallback;
    if (!isFailureCategory(failure.category)) return fallback;
    return {
      category: failure.category,
      stage: "stage" in failure && isFailureStage(failure.stage) ? failure.stage : "unknown",
      http_status: response.status,
      ...reasonOf(failure),
    };
  } catch {
    return fallback;
  }
}

export function scanFailureOf(error: unknown): ScanFailure {
  return error instanceof ScanFailedError
    ? error.failure
    : { category: "network_error", stage: "unknown", http_status: null };
}

const REPORTABLE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "heic", "pdf"];

export function failedScanAttempt(file: File, failure: ScanFailure): FailedScanAttempt {
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  return {
    image: file.slice(0, file.size, file.type),
    extension: REPORTABLE_EXTENSIONS.includes(extension) ? extension : "bin",
    failure: { ...failure },
    retryKey: crypto.randomUUID(),
  };
}
