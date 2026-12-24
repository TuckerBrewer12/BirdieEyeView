import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { appCounts } from "@/testing/fixtures/dashboard";
import { FakeDashboardRepository } from "@/testing/fakes/FakeDashboardRepository";
import { appCountsFrom } from "../model";
import { tallyNote } from "../present";
import { useAppCounts } from "../useAppCounts";

function renderCounts(isAppOwner: boolean, repository: FakeDashboardRepository) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return renderHook(() => useAppCounts(isAppOwner, repository), { wrapper });
}

describe("useAppCounts", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("never asks for the counts for anyone else", () => {
    const repository = new FakeDashboardRepository({ appCounts });
    const { result } = renderCounts(false, repository);
    expect(repository.appCountsRequests).toBe(0);
    expect(result.current).toMatchObject({ counts: null, failed: false });
  });

  it("picks up a new scan while the page stays open", async () => {
    const repository = new FakeDashboardRepository({ appCounts });
    const { result } = renderCounts(true, repository);
    await waitFor(() => expect(result.current.counts?.scansFailed).toBe(5));

    repository.appCounts = { ...appCounts, scans_failed: 6, recent_scans: [...appCounts.recent_scans, false] };
    await act(() => vi.advanceTimersByTimeAsync(15_000));
    await waitFor(() => expect(result.current.counts?.scansFailed).toBe(6));
    expect(result.current.counts?.recentScans.at(-1)).toBe(false);
  });

  it("says when the counts failed, and loads them on retry", async () => {
    const repository = new FakeDashboardRepository();
    const { result } = renderCounts(true, repository);
    await waitFor(() => expect(result.current.failed).toBe(true));

    repository.appCounts = appCounts;
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.counts?.users).toBe(1284));
    expect(result.current.failed).toBe(false);
  });
});

describe("tallyNote", () => {
  const counts = appCountsFrom(appCounts);

  it("says when counting started, and when older marks are left off", () => {
    expect(tallyNote(counts)).toBe("Counting since Jun 1.");
    expect(tallyNote({ ...counts, scansWorked: 132 })).toBe("Counting since Jun 1. Showing the last 37.");
  });

  it("waits for the first scan", () => {
    expect(tallyNote({ ...counts, scansWorked: 0, scansFailed: 0, recentScans: [], scansCountedSince: null })).toBe(
      "The first scan adds the first mark.",
    );
  });
});
