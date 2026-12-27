import {
  isFailureCategory,
  isFailureReason,
  isFailureStage,
  type FailedScanAttempt,
  type FailureReason,
  type PhotoFailure,
  type PhotoNumber,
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

export class UnreadPhotosError extends Error {
  readonly photos: readonly PhotoFailure[];

  constructor(photos: readonly PhotoFailure[]) {
    super(photos[0].message);
    this.name = "UnreadPhotosError";
    this.photos = photos;
  }
}

const REFUSED_PHOTO_STATUSES: readonly (number | null)[] = [400, 413, 422, 500];

function isAboutThePhoto({ category, http_status: status }: ScanFailure): boolean {
  return category === "unreadable_scores" || (category === "http_error" && REFUSED_PHOTO_STATUSES.includes(status));
}

export function photoReadFailure(photo: PhotoNumber, error: unknown): PhotoFailure[] {
  if (!(error instanceof ScanFailedError) || !isAboutThePhoto(error.failure)) return [];
  return [{ photo, message: error.message, about: "photo", failure: error.failure }];
}

const REASONS_IN_ONE_PHOTO: readonly (FailureReason | undefined)[] = ["HOLE_NUMBERS_NOT_FOUND", "HOLES_NOT_READ"];
const REASONS_IN_THE_PAIR: readonly (FailureReason | undefined)[] = [
  "TWO_FRONT_NINES", "TWO_BACK_NINES", "TOO_MANY_HOLES", "UNEVEN_NINES", "GOLFERS_DONT_MATCH",
];

function whatFailed({ photos = [], reason }: ScanFailure): PhotoFailure["about"] {
  if (photos.length === 1 || REASONS_IN_ONE_PHOTO.includes(reason)) return "photo";
  return REASONS_IN_THE_PAIR.includes(reason) ? "pair" : "card";
}

export function photoFailuresOf(error: unknown): readonly PhotoFailure[] {
  if (error instanceof UnreadPhotosError) return error.photos;
  if (!(error instanceof ScanFailedError)) return [];
  const { message, failure } = error;
  const about = whatFailed(failure);
  return (failure.photos ?? []).map((photo) => ({ photo, message, about, failure }));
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

function photosOf(failure: object): Pick<ScanFailure, "photos"> {
  const named: unknown[] = "photos" in failure && Array.isArray(failure.photos) ? failure.photos : [];
  const photos = named.filter((photo) => photo === 1 || photo === 2);
  return photos.length > 0 ? { photos } : {};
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
      ...photosOf(failure),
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
