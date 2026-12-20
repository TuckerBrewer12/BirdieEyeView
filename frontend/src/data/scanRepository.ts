import { PlayerChoiceNeeded, type ScanPlayer } from "@/domain/scan";
import { api } from "@/lib/api";
import { ScanFailedError } from "@/lib/scanReports";
import type { SaveScanRequestDto, ScanDto, ScanPlayerOptionDto } from "@/types/api";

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
  save(request: SaveScanRequestDto): Promise<string>;
}

export function scanPlayerFrom(dto: ScanPlayerOptionDto): ScanPlayer {
  return {
    player: dto.player,
    holes: dto.hole_scores.map((hole) => ({ hole: hole.hole_number, strokes: hole.strokes })),
  };
}

export type ScanClient = Pick<typeof api, "readScanText" | "extractScan" | "saveScan">;

export function createScanRepository(client: ScanClient = api): ScanRepository {
  return {
    readText(photo) {
      return client.readScanText(photo);
    },

    async extract({ photo, userContext, ocrText, courseId, signal }) {
      const fields: Record<string, string | File> = { file: photo };
      if (courseId) fields.course_id = courseId;
      if (userContext.trim()) fields.user_context = userContext.trim();
      if (ocrText) fields.ocr_text = ocrText;
      try {
        return await client.extractScan(fields, signal);
      } catch (error) {
        if (error instanceof ScanFailedError && error.players.length > 0) {
          throw new PlayerChoiceNeeded(error.players.map(scanPlayerFrom));
        }
        throw error;
      }
    },

    async save(request) {
      const saved = await client.saveScan(request);
      return saved.id;
    },
  };
}

export const scanRepository = createScanRepository();
