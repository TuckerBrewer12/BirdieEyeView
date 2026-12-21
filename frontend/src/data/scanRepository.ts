import { api } from "@/lib/api";
import type { CreateRoundDto, ScanDto } from "@/types/api";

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
  save(request: CreateRoundDto, idempotencyKey: string): Promise<string>;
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
    return api.extractScan(fields, signal);
  },

  async save(request, idempotencyKey) {
    const saved = await api.createRound(request, idempotencyKey);
    return saved.id ?? "";
  },
};
