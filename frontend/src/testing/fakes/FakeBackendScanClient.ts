import type { ScanClient } from "../../data/scanRepository";
import { readScanReply } from "@/lib/api";
import type { FakeBackend } from "./FakeBackend";

export class FakeBackendScanClient implements ScanClient {
  readonly backend: FakeBackend;

  constructor(backend: FakeBackend) {
    this.backend = backend;
  }

  readScanText = async (): Promise<string | null> => null;

  extractScan: ScanClient["extractScan"] = async (fields) => {
    const text = Object.fromEntries(Object.entries(fields).filter(([, value]) => typeof value === "string"));
    const reply = await this.backend.respond("POST", "/api/scan/extract", text);
    return readScanReply(Response.json(reply.body, { status: reply.status }));
  };

  saveScan: ScanClient["saveScan"] = async (request) => {
    const reply = await this.backend.respond("POST", "/api/scan/save", request);
    return reply.body as Awaited<ReturnType<ScanClient["saveScan"]>>;
  };
}
