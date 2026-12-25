import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import type { ReactNode } from "react";
import { FakeScanRepository, type FakeScanRepositorySeed } from "@/testing/fakes/FakeScanRepository";
import { FakeScanReportRepository } from "@/testing/fakes/FakeScanReportRepository";
import { SCANNED_COURSE_NAME, scannedCard } from "@/testing/fixtures/scan";
import { useTryItYourselfViewModel } from "../useTryItYourselfViewModel";

function wrapper({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}

function renderVm(seed: FakeScanRepositorySeed = { result: scannedCard }) {
  const repository = new FakeScanRepository(seed);
  const reports = new FakeScanReportRepository();
  const view = renderHook(() => useTryItYourselfViewModel(repository, reports), { wrapper });
  return { repository, reports, ...view };
}

const photo = () => new File(["card"], "card.jpg", { type: "image/jpeg" });

async function pick(result: { current: ReturnType<typeof useTryItYourselfViewModel> }, file = photo()) {
  act(() => result.current.pickPhoto(file));
  await waitFor(() => expect(result.current.photo).toBe(file));
  return file;
}

describe("useTryItYourselfViewModel", () => {
  it("reads the card's text as soon as a photo is picked, and sends it with the scan", async () => {
    const { result, repository } = renderVm({ result: scannedCard, text: "HOLE 1 2 3" });
    const file = await pick(result);
    await waitFor(() => expect(repository.readPhotos).toEqual([file]));

    act(() => result.current.setCard({ name: "Sam", putts: true }));
    act(() => result.current.extract());

    await waitFor(() => expect(repository.extractRequests).toHaveLength(1));
    expect(repository.extractRequests[0]).toEqual({
      photo: file,
      userContext: "my name is Sam. name on score row. row order: score, putts",
      ocrText: "HOLE 1 2 3",
    });
  });

  it("reads a different photo picked after leaving the page and coming back, not the first photo's text", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const samePage = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );
    const visit = (text: string) => {
      const repository = new FakeScanRepository({ result: scannedCard, text });
      const view = renderHook(() => useTryItYourselfViewModel(repository, new FakeScanReportRepository()), {
        wrapper: samePage,
      });
      return { repository, ...view };
    };
    const first = visit("FIRST CARD");
    await pick(first.result);
    await waitFor(() => expect(first.repository.readPhotos).toHaveLength(1));
    first.unmount();

    const second = visit("SECOND CARD");
    const other = await pick(second.result, new File(["other"], "other.jpg", { type: "image/jpeg" }));
    await waitFor(() => expect(second.repository.readPhotos).toEqual([other]));
    act(() => second.result.current.extract());

    await waitFor(() => expect(second.repository.extractRequests).toHaveLength(1));
    expect(second.repository.extractRequests[0]).toMatchObject({ photo: other, ocrText: "SECOND CARD" });
  });

  it("scans without the text when none came back", async () => {
    const { result, repository } = renderVm({ result: scannedCard, text: null });
    await pick(result);
    await waitFor(() => expect(repository.readPhotos).toHaveLength(1));

    act(() => result.current.extract());

    await waitFor(() => expect(repository.extractRequests).toHaveLength(1));
    expect(repository.extractRequests[0].ocrText).toBeNull();
  });

  it("shows the scan in progress, then the card as a round", async () => {
    const { result, repository } = renderVm({ result: scannedCard, holdExtract: true });
    await pick(result);

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    expect(result.current.phase).toBe(0);

    act(() => repository.finishExtract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.round?.course?.name).toBe(SCANNED_COURSE_NAME);
    expect(result.current.hasScores).toBe(true);
  });

  it("returns to the photo with the reason when the scan fails", async () => {
    const { result } = renderVm({ extractError: "We couldn't read that card." });
    const file = await pick(result);

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.error).toBe("We couldn't read that card."));
    expect(result.current.step).toBe("upload");
    expect(result.current.photo).toBe(file);
  });

  it("clears the last failure when another photo is picked", async () => {
    const { result } = renderVm({ extractError: "We couldn't read that card." });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.error).not.toBeNull());

    await pick(result);

    expect(result.current.error).toBeNull();
  });

  it("starts over with no photo and no scan", async () => {
    const { result } = renderVm();
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("review"));

    act(() => result.current.reset());

    expect(result.current.step).toBe("upload");
    expect(result.current.photo).toBeNull();
    expect(result.current.round).toBeNull();
  });

  it("offers a failed scan as a report, and a new photo or a reset drops it", async () => {
    const { result, reports } = renderVm({ extractError: "We couldn't read that card." });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.report.available).toBe(true));

    await act(async () => result.current.report.submit());
    await act(async () => reports.saveNext());
    await waitFor(() => expect(result.current.report.status).toBe("sent"));

    await pick(result);
    expect(result.current.report.available).toBe(false);

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.report.available).toBe(true));
    act(() => result.current.reset());
    expect(result.current.report.available).toBe(false);
  });
});
