import type { ScanClient } from "../../data/scanRepository";
import { readScanReply } from "@/lib/api";
import type { FakeBackend } from "./FakeBackend";
import { cardTextOf } from "./scanResponses";

export class FakeBackendScanClient implements ScanClient {
  readonly backend: FakeBackend;
  readonly forms: Record<string, string | File>[] = [];

  constructor(backend: FakeBackend) {
    this.backend = backend;
  }

  readScanText = async (): Promise<string | null> => null;

  readPhotoText = async (photo: File): Promise<string> => cardTextOf(photo.name);

  extractScan: ScanClient["extractScan"] = async (fields) => {
    this.forms.push(fields);
    const text = Object.fromEntries(Object.entries(fields).filter(([, value]) => typeof value === "string"));
    const reply = await this.backend.respond("POST", "/api/scan/extract", text);
    return readScanReply(Response.json(reply.body, { status: reply.status }));
  };

  saveScan: ScanClient["saveScan"] = async (request) => {
    const reply = await this.backend.respond("POST", "/api/scan/save", request);
    return reply.body as Awaited<ReturnType<ScanClient["saveScan"]>>;
  };
}
