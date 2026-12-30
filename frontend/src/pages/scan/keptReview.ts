import { forgetTabValue, readTabValue, writeTabValue } from "@/data/tabStorage";
import type { ReviewCourse, ScanReviewDraft } from "./scanModel";

const KEPT_REVIEW_KEY = "scanReview";
export const KEPT_REVIEW_MS = 24 * 60 * 60 * 1000;
const COURSE_STATUSES: ReviewCourse["status"][] = ["linked", "named", "picking"];

interface KeptReview {
  userId: string;
  keptAt: number;
  review: ScanReviewDraft;
}

function isReview(value: unknown): value is ScanReviewDraft {
  if (typeof value !== "object" || value === null) return false;
  const { scan, holes, date, course } = value as Partial<ScanReviewDraft>;
  return (
    Array.isArray(scan?.round?.hole_scores) &&
    typeof scan.confidence === "object" &&
    typeof holes === "object" &&
    holes !== null &&
    typeof date === "string" &&
    course !== undefined &&
    COURSE_STATUSES.includes(course.status)
  );
}

export function keepReview(userId: string, review: ScanReviewDraft, now: number = Date.now()): void {
  writeTabValue(KEPT_REVIEW_KEY, { userId, keptAt: now, review } satisfies KeptReview);
}

export function forgetKeptReview(): void {
  forgetTabValue(KEPT_REVIEW_KEY);
}

export function keptReview(userId: string, now: number = Date.now()): ScanReviewDraft | null {
  const kept = readTabValue(KEPT_REVIEW_KEY) as Partial<KeptReview> | null;
  if (kept?.userId !== userId || typeof kept.keptAt !== "number" || now - kept.keptAt > KEPT_REVIEW_MS) return null;
  return isReview(kept.review) ? kept.review : null;
}
