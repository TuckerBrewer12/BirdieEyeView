import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { ReactNode } from "react";
import { configurePreferenceStorage } from "@/data/devicePreferences";
import { keepScanForSignIn } from "@/data/pendingScan";
import { FakeCoursesRepository } from "@/testing/fakes/FakeCoursesRepository";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { FakeScanRepository } from "@/testing/fakes/FakeScanRepository";
import { FakeScanReportRepository } from "@/testing/fakes/FakeScanReportRepository";
import { pebbleBeach } from "@/testing/fixtures/courses";
import { scannedCard, shotsCard } from "@/testing/fixtures/scan";
import { ScanSessionProvider } from "../ScanSessionProvider";
import { useScanPageViewModel } from "../useScanPageViewModel";

const kept = new Map<string, string>();

function renderSignedIn() {
  const rounds = new FakeRoundsRepository();
  const repositories = {
    scan: new FakeScanRepository({ store: rounds.store }),
    courses: new FakeCoursesRepository([pebbleBeach]),
    rounds,
    reports: new FakeScanReportRepository(),
  };
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>
      <ScanSessionProvider signedIn>{children}</ScanSessionProvider>
    </QueryClientProvider>
  );
  return renderHook(() => useScanPageViewModel("user-1", repositories), { wrapper });
}

const keep = (stored: Record<string, unknown>) =>
  kept.set("pendingScan", JSON.stringify({ keptAt: Date.now(), holes: 18, ...stored }));

async function resumed() {
  const view = renderSignedIn();
  await waitFor(() => expect(view.result.current.step).toBe("review"));
  return view;
}

describe("a scan resumed after sign in", () => {
  beforeEach(() =>
    configurePreferenceStorage({
      getItem: (key) => kept.get(key) ?? null,
      setItem: (key, value) => void kept.set(key, value),
      removeItem: (key) => void kept.delete(key),
    }),
  );
  afterEach(() => {
    kept.clear();
    configurePreferenceStorage(null);
  });

  it("keeps the rows the golfer said the card records, so a score alone on it waits for the rest", async () => {
    keepScanForSignIn({ scan: scannedCard, holes: 18, rows: ["score", "putts", "shots"] });
    const { result } = await resumed();
    expect(result.current.review.recordsShots).toBe(true);

    act(() => result.current.review.setPutts(1, null));

    expect(result.current.review.notes).toEqual([{ hole: 1, message: "add the shots to green and putts." }]);
    expect(result.current.review.canSave).toBe(false);
  });

  it("takes a scan kept without its rows as recording the rows it has values in", async () => {
    keep({ scan: scannedCard });
    const { result } = await resumed();
    expect(result.current.review.recordsShots).toBe(false);

    act(() => result.current.review.setPutts(1, null));

    expect(result.current.review.notes).toEqual([]);
    expect(result.current.review.canSave).toBe(true);
  });

  it("takes a kept scan with shots to green in it as recording them", async () => {
    keep({ scan: shotsCard });
    const { result } = await resumed();
    expect(result.current.review.recordsShots).toBe(true);
  });

  it("opens a scan whose kept rows can't be read, the same way", async () => {
    keep({ scan: shotsCard, rows: ["putts", "elbow"] });
    const { result } = await resumed();
    expect(result.current.review.recordsShots).toBe(true);
    expect(result.current.review.canSave).toBe(true);
  });
});
