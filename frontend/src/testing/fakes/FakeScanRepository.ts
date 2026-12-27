import { scanPlayerFrom, type ExtractRequest, type ScanRepository } from "../../data/scanRepository";
import { PlayerChoiceNeeded } from "../../domain/scan";
import type { SaveScanRequestDto, ScanDto } from "../../types/api";
import { InMemoryRounds } from "./InMemoryRounds";
import { chosenPlayer, playerChoiceFor, unreadCardReply, type UnreadCard } from "./scanResponses";
import { ScanFailedError } from "@/lib/scanReports";

export type EarlyReadFailure = "nothing" | "throws";

export interface FakeScanRepositorySeed {
  result?: ScanDto;
  players?: readonly ScanDto[];
  text?: string | null;
  texts?: Record<string, string>;
  earlyReads?: Record<string, EarlyReadFailure>;
  unreadPhotos?: Record<string, string | ScanFailedError>;
  holdReads?: boolean;
  extractError?: string;
  unreadCard?: UnreadCard;
  holdExtract?: boolean;
  store?: InMemoryRounds;
}

export class FakeScanRepository implements ScanRepository {
  readonly readPhotos: File[] = [];
  readonly extractRequests: ExtractRequest[] = [];
  readonly store: InMemoryRounds;
  private seed: FakeScanRepositorySeed;
  private release: (() => void) | null = null;
  private releaseReads: (() => void)[] = [];

  constructor(seed: FakeScanRepositorySeed = {}) {
    this.seed = seed;
    this.store = seed.store ?? new InMemoryRounds();
  }

  get saveRequests(): SaveScanRequestDto[] {
    return this.store.savedScans;
  }

  async readText(photo: File): Promise<string | null> {
    this.readPhotos.push(photo);
    await this.readFinished();
    const failure = this.seed.earlyReads?.[photo.name];
    if (failure === "throws") throw new Error("We couldn't complete your request. Please try again.");
    return failure === "nothing" ? null : this.textOf(photo);
  }

  async readPhotoText(photo: File): Promise<string> {
    this.readPhotos.push(photo);
    await this.readFinished();
    const refusal = this.seed.unreadPhotos?.[photo.name];
    if (refusal instanceof ScanFailedError) throw refusal;
    if (refusal) {
      throw new ScanFailedError(refusal, { category: "unreadable_scores", stage: "ocr", http_status: 422 });
    }
    return this.textOf(photo) ?? "";
  }

  private textOf(photo: File): string | null {
    return this.seed.texts?.[photo.name] ?? this.seed.text ?? null;
  }

  private async readFinished(): Promise<void> {
    if (this.seed.holdReads) await new Promise<void>((resolve) => this.releaseReads.push(resolve));
  }

  finishReads(): void {
    for (const release of this.releaseReads.splice(0)) release();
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
    if (this.seed.unreadCard) {
      const reply = unreadCardReply(this.seed.unreadCard);
      throw new ScanFailedError(reply.detail, { ...reply.failure, http_status: 422 });
    }
    if (this.seed.players) {
      const player = chosenPlayer(request.userContext);
      if (player == null) throw new PlayerChoiceNeeded(playerChoiceFor(this.seed.players).players.map(scanPlayerFrom));
      if (player <= this.seed.players.length) return this.seed.players[player - 1];
    }
    if (!this.seed.result) throw new ScanFailedError("Could not read this scorecard.", failure);
    return this.seed.result;
  }

  async save(request: SaveScanRequestDto): Promise<string> {
    return this.store.saveScan(request);
  }

  cardReadsNextTime(): void {
    this.seed = { ...this.seed, unreadCard: undefined };
  }

  finishExtract(): void {
    this.release?.();
    this.release = null;
  }
}
