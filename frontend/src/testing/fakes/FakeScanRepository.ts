import type { ExtractRequest, ScanRepository } from "../../data/scanRepository";
import type { SaveScanRequestDto, ScanDto } from "../../types/api";
import { InMemoryRounds } from "./InMemoryRounds";
import { ScanFailedError } from "@/lib/scanReports";

export interface FakeScanRepositorySeed {
  result?: ScanDto;
  text?: string | null;
  extractError?: string;
  holdExtract?: boolean;
  holdRead?: boolean;
  store?: InMemoryRounds;
}

export class FakeScanRepository implements ScanRepository {
  readonly readPhotos: File[] = [];
  readonly extractRequests: ExtractRequest[] = [];
  readonly store: InMemoryRounds;
  private readonly seed: FakeScanRepositorySeed;
  private release: (() => void) | null = null;
  private settleRead: { finish: () => void; fail: (error: Error) => void } | null = null;

  constructor(seed: FakeScanRepositorySeed = {}) {
    this.seed = seed;
    this.store = seed.store ?? new InMemoryRounds();
  }

  get saveRequests(): SaveScanRequestDto[] {
    return this.store.savedScans;
  }

  async readText(photo: File): Promise<string | null> {
    this.readPhotos.push(photo);
    if (this.seed.holdRead) {
      await new Promise<void>((finish, fail) => {
        this.settleRead = { finish, fail };
      });
    }
    return this.seed.text ?? null;
  }

  async extract(request: ExtractRequest): Promise<ScanDto> {
    this.extractRequests.push(request);
    if (this.seed.holdExtract) {
      await new Promise<void>((resolve, reject) => {
        this.release = resolve;
        request.signal?.addEventListener("abort", () => reject(new DOMException("The read was stopped.", "AbortError")));
      });
    }
    const failure = { category: "extraction_failed", stage: "parse", http_status: 500 } as const;
    if (this.seed.extractError) throw new ScanFailedError(this.seed.extractError, failure);
    if (!this.seed.result) throw new ScanFailedError("Could not read this scorecard.", failure);
    return this.seed.result;
  }

  async save(request: SaveScanRequestDto): Promise<string> {
    return this.store.saveScan(request);
  }

  get cardReads(): number {
    return this.readPhotos.length + this.extractRequests.filter((request) => request.ocrText === null).length;
  }

  finishRead(): void {
    this.settleRead?.finish();
  }

  failRead(): void {
    this.settleRead?.fail(new Error("The text could not be read."));
  }

  finishExtract(): void {
    this.release?.();
    this.release = null;
  }
}
