import { api } from "@/lib/api";
import { throughOutage } from "./throughOutage";
import { scanFailureOf } from "@/lib/scanReports";
import type { SaveScanRequestDto, ScanDto } from "@/types/api";

export const LONGEST_READ_OUTAGE_MS = 60_000;

function lostOnTheWay(error: unknown): boolean {
  const { category, http_status } = scanFailureOf(error);
  return category === "network_error" || [502, 503, 504].includes(http_status ?? 0);
}

export interface ExtractRequest {
  photo: File;
  userContext: string;
  ocrText: string | null;
  courseId?: string | null;
  signal?: AbortSignal;
}

export interface ScanRepository {
  readText(photo: File): Promise<string | null>;
  extract(request: ExtractRequest): Promise<ScanDto>;
  save(request: SaveScanRequestDto, idempotencyKey: string): Promise<string>;
}

export const scanRepository: ScanRepository = {
  readText(photo) {
    return api.readScanText(photo);
  },

  extract({ photo, userContext, ocrText, courseId, signal }) {
    const fields: Record<string, string | File> = { file: photo };
    if (courseId) fields.course_id = courseId;
    if (userContext.trim()) fields.user_context = userContext.trim();
    if (ocrText) fields.ocr_text = ocrText;
    return throughOutage(() => api.extractScan(fields, signal), {
      longestMs: LONGEST_READ_OUTAGE_MS,
      signal,
      isLost: lostOnTheWay,
    });
  },

  async save(request, idempotencyKey) {
    const saved = await api.saveScan(request, idempotencyKey);
    return saved.id;
  },
};
