import { api } from "@/lib/api";
import { readThroughOutage } from "./readThroughOutage";
import type { SaveScanRequestDto, ScanDto } from "@/types/api";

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
    return readThroughOutage(() => api.extractScan(fields, signal), signal);
  },

  async save(request, idempotencyKey) {
    const saved = await api.saveScan(request, idempotencyKey);
    return saved.id;
  },
};
