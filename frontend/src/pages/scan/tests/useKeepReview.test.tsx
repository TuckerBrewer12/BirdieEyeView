import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useState, type ReactNode } from "react";
import { configureTabStorage } from "@/data/tabStorage";
import { FakeScanRepository } from "@/testing/fakes/FakeScanRepository";
import { scannedCard } from "@/testing/fixtures/scan";
import type { SaveScanRequestDto } from "@/types/api";
import { KEPT_REVIEW_MS, keepReview, keptReview } from "../keptReview";
import { reviewFromScan, saveRequestFrom, withHoleEdit, type ScanReviewDraft } from "../scanModel";
import { newScanSession } from "../scanSession";
import { useKeepReview } from "../useKeepReview";
import { useSaveScan } from "../useSaveScan";

const stored = new Map<string, string>();
const storage = {
  getItem: (key: string) => stored.get(key) ?? null,
  setItem: (key: string, value: string) => void stored.set(key, value),
  removeItem: (key: string) => void stored.delete(key),
};

class HeldScanRepository extends FakeScanRepository {
  private settle: ((failed: boolean) => void) | null = null;

  override async save(request: SaveScanRequestDto, idempotencyKey: string): Promise<string> {
    const failed = await new Promise<boolean>((resolve) => {
      this.settle = resolve;
    });
    if (failed) throw new Error("Could not save this round.");
    return super.save(request, idempotencyKey);
  }

  get saving(): boolean {
    return this.settle !== null;
  }

  finish(failed: boolean): void {
    this.settle?.(failed);
    this.settle = null;
  }
}

const card = withHoleEdit(reviewFromScan(scannedCard, "2026-10-15"), 3, { strokes: 9, putts: null });

function openTab(userId: string | null, opened: ScanReviewDraft | null = null) {
  const scan = new HeldScanRepository();
  const client = new QueryClient();
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const view = renderHook(
    ({ user }: { user: string | null }) => {
      const [session, setSession] = useState(() => ({ ...newScanSession(), review: opened }));
      useKeepReview(user, session.review, setSession);
      return { session, setSession, save: useSaveScan("user-1", scan) };
    },
    { wrapper, initialProps: { user: userId } },
  );
  return { ...view, scan };
}

describe("useKeepReview", () => {
  beforeEach(() => configureTabStorage(storage));
  afterEach(() => {
    stored.clear();
    configureTabStorage(null);
    onlineManager.setOnline(true);
  });

  it("brings a card back as the golfer left it, once the sign-in is known", () => {
    openTab("user-1", card).unmount();
    const { result, rerender } = openTab(null);
    expect(result.current.session.review).toBeNull();
    rerender({ user: "user-1" });
    expect(result.current.session.review).toEqual(card);
    expect(keptReview("user-1")).toEqual(card);
  });

  it("leaves a card already on screen alone", () => {
    keepReview("user-1", card);
    const newer = reviewFromScan(scannedCard, "2026-10-16");
    const { result } = openTab("user-1", newer);
    expect(result.current.session.review).toEqual(newer);
    expect(keptReview("user-1")).toEqual(newer);
  });

  it("never shows one golfer's card to another", () => {
    keepReview("user-1", card);
    const { result } = openTab("user-2");
    expect(result.current.session.review).toBeNull();
    expect(stored.size).toBe(0);
  });

  it("forgets the card at sign out and when it leaves the screen", () => {
    const { result, rerender } = openTab("user-1", card);
    rerender({ user: null });
    expect(stored.size).toBe(0);
    rerender({ user: "user-1" });
    expect(keptReview("user-1")).toEqual(card);
    act(() => result.current.setSession(newScanSession()));
    expect(stored.size).toBe(0);
  });

  it("lets go of a card while its save is on the way, and keeps it again if the save fails", async () => {
    const { result, scan } = openTab("user-1", card);
    act(() => result.current.save.mutate({ request: saveRequestFrom("user-1", card), idempotencyKey: "key-1" }));
    await waitFor(() => expect(scan.saving).toBe(true));
    await waitFor(() => expect(keptReview("user-1")).toBeNull());
    act(() => scan.finish(true));
    await waitFor(() => expect(keptReview("user-1")).toEqual(card));
  });

  it("holds on to a card whose save is still waiting for a connection", async () => {
    const { result } = openTab("user-1", card);
    act(() => onlineManager.setOnline(false));
    act(() => result.current.save.mutate({ request: saveRequestFrom("user-1", card), idempotencyKey: "key-1" }));
    await waitFor(() => expect(result.current.save.isPaused).toBe(true));
    expect(keptReview("user-1")).toEqual(card);
  });

  it("ignores a card that is too old or no longer looks like one", () => {
    keepReview("user-1", card, 0);
    expect(keptReview("user-1", KEPT_REVIEW_MS + 1)).toBeNull();
    stored.set("scanReview", JSON.stringify({ userId: "user-1", keptAt: Date.now(), review: { scan: {} } }));
    expect(keptReview("user-1")).toBeNull();
    stored.set("scanReview", "{not json");
    expect(keptReview("user-1")).toBeNull();
  });
});
