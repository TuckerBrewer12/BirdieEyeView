import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ScanFailedError } from "@/lib/scanReports";
import { LONGEST_OUTAGE_MS } from "../readThroughOutage";
import { scanRepository } from "../scanRepository";

const request = { photo: new File(["card"], "card.jpg"), userContext: "", ocrText: null };
const CARD = { round: { course: null } };

let reads: number;
let site: "up" | "gateway error" | "unreachable";
let cardAnswer: () => Response;
let signals: Array<AbortSignal | null | undefined>;

const read = (signal?: AbortSignal) => scanRepository.extract({ ...request, signal });

beforeEach(() => {
  vi.useFakeTimers();
  reads = 0;
  signals = [];
  site = "up";
  cardAnswer = () => Response.json(CARD);
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const isRead = url.endsWith("/api/scan/extract");
    if (isRead) {
      reads += 1;
      signals.push(init?.signal);
    }
    if (site === "unreachable") throw new TypeError("Failed to fetch");
    if (site === "gateway error") return new Response("<html>", { status: 502 });
    return isRead ? cardAnswer() : Response.json({ status: "ok", database: true });
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("reading a card while the server is away", () => {
  it.each(["gateway error", "unreachable"] as const)("reads it once the server is back, after a %s", async (outage) => {
    site = outage;
    const card = read();
    await vi.advanceTimersByTimeAsync(8_000);
    expect(reads).toBe(1);

    site = "up";
    await vi.advanceTimersByTimeAsync(4_000);

    await expect(card).resolves.toEqual(CARD);
    expect(reads).toBe(2);
  });

  it("gives the error back when the server stays away", async () => {
    site = "unreachable";
    const card = expect(read()).rejects.toBeInstanceOf(ScanFailedError);

    await vi.advanceTimersByTimeAsync(LONGEST_OUTAGE_MS + 15_000);

    await card;
    expect(reads).toBe(1);
  });

  it("stops at once when the golfer cancels", async () => {
    site = "unreachable";
    const cancel = new AbortController();
    const card = expect(read(cancel.signal)).rejects.toBeInstanceOf(ScanFailedError);
    await vi.advanceTimersByTimeAsync(500);

    cancel.abort();
    await card;
    site = "up";
    await vi.advanceTimersByTimeAsync(LONGEST_OUTAGE_MS);

    expect(reads).toBe(1);
    expect(signals).toEqual([cancel.signal]);
  });
});

it("sends a card at most three times when every read is cut off", async () => {
  cardAnswer = () => {
    throw new TypeError("Failed to fetch");
  };
  const card = expect(read()).rejects.toBeInstanceOf(ScanFailedError);

  await vi.advanceTimersByTimeAsync(LONGEST_OUTAGE_MS);

  await card;
  expect(reads).toBe(3);
});

it.each([400, 422, 429, 500])("never sends a card again after a %i, which is an answer", async (status) => {
  cardAnswer = () => Response.json({ detail: "no" }, { status });

  await expect(read()).rejects.toBeInstanceOf(ScanFailedError);

  expect(reads).toBe(1);
});
