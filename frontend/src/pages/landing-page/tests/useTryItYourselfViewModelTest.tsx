import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import type { ReactNode } from "react";
import { configurePreferenceStorage } from "@/data/devicePreferences";
import { pendingScan } from "@/data/pendingScan";
import { FakeScanRepository, type FakeScanRepositorySeed } from "@/testing/fakes/FakeScanRepository";
import { FakeScanReportRepository } from "@/testing/fakes/FakeScanReportRepository";
import {
  NINE_SCORE,
  SCANNED_COURSE_NAME,
  SECOND_PLAYER_SCORE,
  cardPlayers,
  backNineCard,
  nineCard,
  scannedCard,
  twoGolfersNine,
} from "@/testing/fixtures/scan";
import { FRONT_HOLES } from "@/domain/course";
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

const kept = new Map<string, string>();

const photo = () => new File(["card"], "card.jpg", { type: "image/jpeg" });

async function pick(result: { current: ReturnType<typeof useTryItYourselfViewModel> }, file = photo()) {
  act(() => result.current.pickPhoto(file));
  await waitFor(() => expect(result.current.photo).toBe(file));
  return file;
}

describe("useTryItYourselfViewModel", () => {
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

  it("keeps the rows the golfer said the card records for sign in", async () => {
    const { result } = renderVm({ result: scannedCard });
    await pick(result);
    act(() => result.current.setCard({ putts: true, shotsToGreen: true }));

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(pendingScan()?.rows).toEqual(["score", "putts", "shots"]);
  });

  it("tells the scan a nine was played and shows the nine as one", async () => {
    const { result, repository } = renderVm({ result: nineCard });
    await pick(result);
    act(() => result.current.setCard({ holes: 9 }));

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(repository.extractRequests[0].userContext).toBe("no putts recorded. 9 holes played");
    expect(result.current.round?.playedNine).toBe("front");
    expect(result.current.round?.backNine.holes).toEqual([]);
  });

  it("shows a back-nine card read as 9 holes as the back nine", async () => {
    const { result } = renderVm({ result: backNineCard });
    await pick(result);
    act(() => result.current.setCard({ holes: 9 }));

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.round?.playedNine).toBe("back");
    expect(result.current.round?.par).toBe(backNineCard.round.course?.par);
  });

  it("shows only the front nine of a card read on both nines when 9 holes was chosen, as the scan review does", async () => {
    const { result } = renderVm({ result: scannedCard });
    await pick(result);
    act(() => result.current.setCard({ holes: 9 }));

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.round?.playedNine).toBe("front");
    expect(result.current.round?.holes.map((hole) => hole.hole)).toEqual(FRONT_HOLES);
    expect(result.current.round?.score).toBe(NINE_SCORE);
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

  it("asks which player the golfer is, with Player 1 selected, reads nobody yet, and offers no report", async () => {
    const { result, repository } = renderVm({ players: twoGolfersNine });
    await pick(result);

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("player"));
    expect(result.current.playerChoice).toEqual({ players: cardPlayers, selected: 1 });
    expect(repository.extractRequests).toHaveLength(1);
    expect(result.current.error).toBeNull();
    expect(result.current.report.available).toBe(false);
    expect(result.current.round).toBeNull();
  });

  it("confirming the choice as it opens reads Player 1", async () => {
    const { result, repository } = renderVm({ players: twoGolfersNine });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));

    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(repository.extractRequests[1].userContext).toBe("no putts recorded. I am player 1");
    expect(result.current.round?.score).toBe(NINE_SCORE);
  });

  it("reads the player selected, once confirmed, from the same card text and shows their round", async () => {
    const { result, repository } = renderVm({ players: twoGolfersNine, text: "HOLE 1 2 3" });
    await pick(result);
    await waitFor(() => expect(repository.readPhotos).toHaveLength(1));
    act(() => result.current.setCard({ holes: 9 }));
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));

    act(() => result.current.selectPlayer(2));
    expect(result.current.playerChoice?.selected).toBe(2);
    expect(repository.extractRequests).toHaveLength(1);
    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(repository.extractRequests[1]).toMatchObject({
      userContext: "no putts recorded. 9 holes played. I am player 2",
      ocrText: "HOLE 1 2 3",
    });
    expect(result.current.round?.score).toBe(SECOND_PLAYER_SCORE);
  });

  it("keeps the chosen player's nine for sign in, and nothing while the choice is open", async () => {
    const { result } = renderVm({ players: twoGolfersNine });
    await pick(result);
    act(() => result.current.setCard({ holes: 9 }));
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));
    expect(pendingScan()).toBeNull();

    act(() => result.current.selectPlayer(2));
    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(pendingScan()).toEqual({ scan: twoGolfersNine[1], holes: 9, rows: ["score"] });
  });

  it("goes back to the card from the choice, and the next choice starts on Player 1 again", async () => {
    const { result } = renderVm({ players: twoGolfersNine });
    const file = await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));
    act(() => result.current.selectPlayer(2));

    act(() => result.current.backToCard());

    await waitFor(() => expect(result.current.step).toBe("upload"));
    expect(result.current.photo).toBe(file);
    expect(result.current.playerChoice).toBeNull();
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.playerChoice?.selected).toBe(1));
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
