import { act, renderHook, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import { FakeCoursesRepository } from "@/testing/fakes/FakeCoursesRepository";
import { FakeHandler } from "@/testing/fakes/FakeHandler";
import { FakeRoundsRepository } from "@/testing/fakes/FakeRoundsRepository";
import { FakeScanRepository, type FakeScanRepositorySeed } from "@/testing/fakes/FakeScanRepository";
import { FakeScanReportRepository } from "@/testing/fakes/FakeScanReportRepository";
import { pebbleBeach, pebbleBeachSummary } from "@/testing/fixtures/courses";
import { pebbleBeachCourse } from "@/testing/fixtures/roundDetails";
import { SCAN_SLOW_AFTER_MS } from "@/domain/scan";
import {
  BACK_NINE_SCORE,
  NINE_SCORE,
  SCANNED_COURSE_NAME,
  SECOND_PLAYER_SCORE,
  backNineCard,
  cardPlayers,
  nineCard,
  nineOfEighteenCard, scannedCard,
  twoGolfersNine,
} from "@/testing/fixtures/scan";
import { SECOND_PHOTO_UNREAD, TWO_FRONTS, UNREAD_HOLE, unreadCardMessage } from "@/testing/fakes/scanResponses";
import { ScanFailedError } from "@/lib/scanReports";
import { configurePhotoUpload } from "@/data/photoUpload";
import { ScanSessionProvider } from "../ScanSessionProvider";
import {
  useScanPageViewModel,
  type ScanPageRepositories,
  type ScanPageViewModel,
} from "../useScanPageViewModel";

function fakes(seed: FakeScanRepositorySeed = { result: scannedCard }) {
  const rounds = new FakeRoundsRepository();
  const scan = new FakeScanRepository({ store: rounds.store, ...seed });
  const courses = new FakeCoursesRepository([pebbleBeach]);
  courses.fullCourses = [pebbleBeachCourse];
  const reports = new FakeScanReportRepository();
  const repositories: ScanPageRepositories = { scan, courses, rounds, reports };
  return { scan, courses, rounds, reports, repositories };
}

function wrapperFor(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        <ScanSessionProvider>{children}</ScanSessionProvider>
      </QueryClientProvider>
    );
  };
}

const newClient = () => new QueryClient({ defaultOptions: { queries: { retry: 1, retryDelay: 0, staleTime: 30_000 } } });

function renderVm(seed?: FakeScanRepositorySeed) {
  const doubles = fakes(seed);
  const view = renderHook(() => useScanPageViewModel("user-1", doubles.repositories), {
    wrapper: wrapperFor(newClient()),
  });
  return { ...doubles, ...view };
}

type Current = { current: ScanPageViewModel };

const photo = () => new File(["card"], "card.jpg", { type: "image/jpeg" });

async function pick(result: Current, file = photo()) {
  act(() => result.current.pickPhoto(file));
  await waitFor(() => expect(result.current.photo).toBe(file));
  return file;
}

const FRONT = new File(["front"], "front.jpg", { type: "image/jpeg" });
const BACK = new File(["back"], "back.jpg", { type: "image/jpeg" });
const TEXTS = { [FRONT.name]: "HOLE 1 2 3", [BACK.name]: "HOLE 10 11 12" };

async function pickSecond(result: Current, file = BACK) {
  act(() => result.current.pickSecondPhoto(file));
  await waitFor(() => expect(result.current.secondPhoto).toBe(file));
}

async function pickBoth(result: Current) {
  await pick(result, FRONT);
  await pickSecond(result);
}

const namedPhotos = (result: Current) => result.current.photoFailures.map((failure) => failure.photo);

async function failToRead(result: Current) {
  await pickBoth(result);
  act(() => result.current.extract());
  await waitFor(() => expect(result.current.error).not.toBeNull());
}

const refusedWith = (message: string, http_status: number) =>
  new ScanFailedError(message, { category: "http_error", stage: "unknown", http_status });

const timesRead = (scan: FakeScanRepository, file: File) => scan.readPhotos.filter((read) => read === file).length;

async function scanToReview(result: Current) {
  await pick(result);
  act(() => result.current.extract());
  await waitFor(() => expect(result.current.step).toBe("review"));
}

describe("useScanPageViewModel", () => {
  it("starts on the upload step with nothing picked", () => {
    const { result } = renderVm();
    expect(result.current.step).toBe("upload");
    expect(result.current.mode).toBe("scan");
    expect(result.current.photo).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("sends the photo, what's on the card, its text and the picked course with the scan", async () => {
    const { result, scan } = renderVm({ result: scannedCard, text: "HOLE 1 2 3" });
    act(() => result.current.pickPresetCourse(pebbleBeachSummary));
    const file = await pick(result);
    await waitFor(() => expect(scan.readPhotos).toEqual([file]));
    act(() => result.current.setCard({ name: "Sam", putts: true }));

    act(() => result.current.extract());

    await waitFor(() => expect(scan.extractRequests).toHaveLength(1));
    expect(scan.extractRequests[0]).toEqual({
      photo: file,
      userContext: "my name is Sam. name on score row. row order: score, putts",
      ocrText: "HOLE 1 2 3",
      courseId: pebbleBeachSummary.id,
      signal: expect.any(AbortSignal),
    });
  });

  it("opens the review search on the name read off the card when a course was picked first", async () => {
    const { result } = renderVm();
    act(() => result.current.pickPresetCourse(pebbleBeachSummary));
    await pick(result);

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.review.courseSearch.query).toBe(SCANNED_COURSE_NAME);
  });

  it.each([[true, true], [false, false]])(
    "takes 18 holes from the card itself, never from a course picked first (picked: %s)",
    async (pickedFirst, asks) => {
      const { result } = renderVm({ result: nineOfEighteenCard });
      if (pickedFirst) act(() => result.current.pickPresetCourse(pebbleBeachSummary));
      act(() => result.current.setCard({ holes: 9 }));
      await pick(result);

      act(() => result.current.extract());

      await waitFor(() => expect(result.current.step).toBe("review"));
      expect(result.current.review.asksCourseHoles).toBe(asks);
    },
  );

  it("shows the scan in progress, then the card to check", async () => {
    const { result, scan } = renderVm({ result: scannedCard, holdExtract: true });
    await pick(result);

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    expect(result.current.phase).toBe(0);

    act(() => scan.finishExtract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.review.round?.course?.name).toBe(SCANNED_COURSE_NAME);
    expect(result.current.review.round?.holes).toHaveLength(18);
    expect(result.current.review.teeBox).toBe("Blue");
  });

  it("keeps a running scan when the golfer leaves the page and comes back", async () => {
    const doubles = fakes({ result: scannedCard, holdExtract: true });
    const client = newClient();
    const Session = wrapperFor(client);
    let onPage = true;
    const { result, rerender } = renderHook(() => useScanPageViewModel("user-1", doubles.repositories), {
      wrapper: ({ children }) => <Session>{onPage ? children : null}</Session>,
    });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));

    onPage = false;
    rerender();
    act(() => doubles.scan.finishExtract());
    await waitFor(() => expect(client.isMutating()).toBe(0));
    onPage = true;
    rerender();

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(result.current.review.round?.course?.name).toBe(SCANNED_COURSE_NAME);
  });

  it("cancelling a read stops the request and goes back to the photo, with nothing to report", async () => {
    const { result, scan } = renderVm({ result: scannedCard, holdExtract: true });
    const file = await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));

    act(() => result.current.cancelRead());

    await waitFor(() => expect(result.current.step).toBe("upload"));
    expect(scan.extractRequests[0].signal?.aborted).toBe(true);
    expect(result.current.photo).toBe(file);
    expect(result.current.error).toBeNull();
    expect(result.current.report.available).toBe(false);
  });

  it("reads the same photo again after a cancel", async () => {
    const { result, scan } = renderVm({ result: scannedCard, holdExtract: true });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    act(() => result.current.cancelRead());
    await waitFor(() => expect(result.current.step).toBe("upload"));

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    act(() => scan.finishExtract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.extractRequests).toHaveLength(2);
    expect(scan.extractRequests[1].signal?.aborted).toBe(false);
  });

  it("cancels a read started before the golfer left the page and came back", async () => {
    const doubles = fakes({ result: scannedCard, holdExtract: true });
    const Session = wrapperFor(newClient());
    let onPage = true;
    const { result, rerender } = renderHook(() => useScanPageViewModel("user-1", doubles.repositories), {
      wrapper: ({ children }) => <Session>{onPage ? children : null}</Session>,
    });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    onPage = false;
    rerender();
    onPage = true;
    rerender();
    await waitFor(() => expect(result.current.step).toBe("processing"));

    act(() => result.current.cancelRead());

    await waitFor(() => expect(result.current.step).toBe("upload"));
    expect(doubles.scan.extractRequests[0].signal?.aborted).toBe(true);
  });

  it("says a read is slow once it has run past the wait", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const { result } = renderVm({ result: scannedCard, holdExtract: true });
      await pick(result);
      act(() => result.current.extract());
      await waitFor(() => expect(result.current.step).toBe("processing"));
      expect(result.current.slow).toBe(false);

      act(() => {
        vi.advanceTimersByTime(SCAN_SLOW_AFTER_MS / 2);
      });
      expect(result.current.slow).toBe(false);
      act(() => {
        vi.advanceTimersByTime(SCAN_SLOW_AFTER_MS / 2);
      });
      expect(result.current.slow).toBe(true);

      act(() => result.current.cancelRead());
      await waitFor(() => expect(result.current.step).toBe("upload"));
      expect(result.current.slow).toBe(false);
    } finally {
      vi.useRealTimers();
    }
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

  it("offers the failed scan as a report, sent only when asked", async () => {
    const { result, reports } = renderVm({ extractError: "We couldn't read that card." });
    const file = await pick(result);
    expect(result.current.report.available).toBe(false);

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.report.available).toBe(true));
    expect(reports.attempts).toHaveLength(0);

    await act(async () => result.current.report.submit());
    await waitFor(() => expect(result.current.report.status).toBe("sending"));
    await act(async () => reports.saveNext());

    await waitFor(() => expect(result.current.report.status).toBe("sent"));
    const [sent] = reports.attempts;
    expect(sent.failure).toEqual({ category: "extraction_failed", stage: "parse", http_status: 500 });
    expect(sent.image.size).toBe(file.size);
    expect("name" in sent.image).toBe(false);
  });

  it("shows the server's message for an unread hole and reports its reason", async () => {
    const { result, reports } = renderVm({ unreadCard: UNREAD_HOLE });
    await pick(result);
    act(() => result.current.extract());

    await waitFor(() => expect(result.current.error).toBe(unreadCardMessage(UNREAD_HOLE)));
    await act(async () => result.current.report.submit());
    await waitFor(() => expect(reports.attempts[0]?.failure).toEqual({
      category: "unreadable_scores", stage: "parse", http_status: 422, reason: "HOLE_NOT_READ", holes: [7],
    }));
  });

  it("another photo leaves nothing to report", async () => {
    const { result } = renderVm({ extractError: "We couldn't read that card." });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.report.available).toBe(true));

    await pick(result);

    expect(result.current.report.available).toBe(false);
  });

  it("asks which player the golfer is when none was found, with Player 1 selected and nothing to report", async () => {
    const { result, scan } = renderVm({ players: twoGolfersNine });
    await pick(result);
    act(() => result.current.setCard({ name: "G" }));

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("player"));
    expect(result.current.playerChoice).toEqual({ players: cardPlayers, selected: 1 });
    expect(scan.extractRequests).toHaveLength(1);
    expect(result.current.error).toBeNull();
    expect(result.current.report.available).toBe(false);
    expect(result.current.review.round).toBeNull();
  });

  it("confirming the choice as it opens reads Player 1", async () => {
    const { result, scan } = renderVm({ players: twoGolfersNine });
    await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));

    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.extractRequests[1].userContext).toBe("no putts recorded. I am player 1");
    expect(result.current.review.round?.score).toBe(NINE_SCORE);
  });

  it("reads the player selected, once confirmed, from the same card text, then opens their card to check", async () => {
    const { result, scan } = renderVm({ players: twoGolfersNine, text: "HOLE 1 2 3" });
    await pick(result);
    await waitFor(() => expect(scan.readPhotos).toHaveLength(1));
    act(() => result.current.setCard({ name: "G", holes: 9 }));
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));

    act(() => result.current.selectPlayer(2));
    expect(result.current.playerChoice?.selected).toBe(2);
    expect(scan.extractRequests).toHaveLength(1);
    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.extractRequests[1]).toMatchObject({
      userContext: "my name is G. no putts recorded. 9 holes played. I am player 2",
      ocrText: "HOLE 1 2 3",
    });
    expect(result.current.review.round?.score).toBe(SECOND_PLAYER_SCORE);
    expect(result.current.playerChoice).toBeNull();
  });

  it("goes back to the card from the choice, starts the next choice on Player 1, and a new photo drops it", async () => {
    const { result } = renderVm({ players: twoGolfersNine });
    const file = await pick(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));
    act(() => result.current.selectPlayer(2));

    act(() => result.current.backToCard());

    expect(result.current.step).toBe("upload");
    expect(result.current.photo).toBe(file);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));
    expect(result.current.playerChoice?.selected).toBe(1);
    await pick(result);
    expect(result.current.step).toBe("upload");
  });

  it("does nothing on extract before a photo is picked", () => {
    const { result, scan } = renderVm();
    act(() => result.current.extract());
    expect(scan.extractRequests).toHaveLength(0);
    expect(result.current.step).toBe("upload");
  });

  it("switching to manual entry drops the photo and opens the setup", async () => {
    const { result } = renderVm();
    await pick(result);

    act(() => result.current.setMode("manual"));

    expect(result.current.step).toBe("setup");
    expect(result.current.photo).toBeNull();
  });

  it("offers the picked course's tees, and starts a blank card on that course", async () => {
    const { result } = renderVm();
    act(() => result.current.setMode("manual"));
    act(() => result.current.setup.pickCourse(pebbleBeachSummary));
    await waitFor(() => expect(result.current.setup.tees.map((tee) => tee.name)).toEqual(["Blue"]));
    act(() => result.current.setup.setTeeBox("Blue"));
    act(() => result.current.setup.setDate("2026-10-01"));

    act(() => result.current.setup.start());

    expect(result.current.step).toBe("review");
    const { review } = result.current;
    expect(review.linkedName).toBe(pebbleBeachSummary.name);
    expect(review.teeBox).toBe("Blue");
    expect(review.date).toBe("2026-10-01");
    expect(review.toCheck).toEqual([]);
    expect(review.round?.holes.every((hole) => hole.strokes === null)).toBe(true);
    expect(review.round?.holes.map((hole) => hole.par)).toEqual(pebbleBeachCourse.holes.map((hole) => hole.par));
  });

  it("starts eighteen unknown holes under a typed course name", () => {
    const { result } = renderVm();
    act(() => result.current.setMode("manual"));
    act(() => result.current.setup.nameCourse("Muni Nine"));

    act(() => result.current.setup.start());

    const { review } = result.current;
    expect(review.linkedName).toBeUndefined();
    expect(review.customName).toBe("Muni Nine");
    expect(review.round?.holes).toHaveLength(18);
  });

  it("tells the scan a nine was played, checks one nine, and saves it as the front nine", async () => {
    const { result, scan } = renderVm({ result: nineCard });
    act(() => result.current.setCard({ holes: 9 }));
    await scanToReview(result);

    expect(scan.extractRequests[0].userContext).toBe("no putts recorded. 9 holes played");
    expect(result.current.review.round?.frontNine.holes).toHaveLength(9);
    expect(result.current.review.round?.backNine.holes).toEqual([]);
    act(() => result.current.review.save());

    await waitFor(() => expect(result.current.savedRound).not.toBeNull());
    expect(scan.saveRequests[0]).toMatchObject({ nine: "front" });
    expect(scan.saveRequests[0].hole_scores).toHaveLength(9);
    expect(result.current.savedRound?.score).toBe(NINE_SCORE);
  });

  it("opens a back-nine card read as 9 holes on the back nine, and saves it as the back nine", async () => {
    const { result, scan } = renderVm({ result: backNineCard });
    act(() => result.current.setCard({ holes: 9 }));
    await scanToReview(result);

    expect(result.current.review.nine).toBe("back");
    expect(result.current.review.round?.frontNine.holes).toEqual([]);
    act(() => result.current.review.save());

    await waitFor(() => expect(result.current.savedRound).not.toBeNull());
    expect(scan.saveRequests[0]).toMatchObject({ nine: "back" });
    expect(scan.saveRequests[0].hole_scores.map((score) => score.hole_number)).toEqual(
      backNineCard.round.hole_scores.map((score) => score.hole_number),
    );
    expect(result.current.savedRound?.score).toBe(BACK_NINE_SCORE);
  });

  it("saves the checked card and shows the round it became", async () => {
    const { result, scan } = renderVm();
    await scanToReview(result);
    act(() => result.current.review.setDate("2026-10-02"));

    act(() => result.current.review.save());

    await waitFor(() => expect(result.current.step).toBe("success"));
    await waitFor(() => expect(result.current.savedRound).not.toBeNull());
    const [sent] = scan.saveRequests;
    expect(sent.user_id).toBe("user-1");
    expect(sent.course_name).toBe(SCANNED_COURSE_NAME);
    expect(sent.date).toBe("2026-10-02");
    expect(sent.hole_scores.map((score) => score.strokes)).toEqual(
      scannedCard.round.hole_scores.map((score) => score.strokes),
    );
    expect(result.current.savedRound?.id).toMatch(/^scanned-/);
    expect(result.current.savedRound?.score).toBe(
      scannedCard.round.hole_scores.reduce((total, score) => total + (score.strokes ?? 0), 0),
    );
  });

  it("opening the saved round ends the scan", async () => {
    const { result } = renderVm();
    await scanToReview(result);
    act(() => result.current.review.save());
    await waitFor(() => expect(result.current.step).toBe("success"));
    const open = new FakeHandler<[string]>();

    act(() => result.current.openSavedRound(open.handle));

    expect(open.calls).toHaveLength(1);
    expect(open.calls[0][0]).toMatch(/^scanned-/);
    expect(result.current.step).toBe("upload");
    expect(result.current.review.round).toBeNull();
  });

  it("says the round saved even when it can't be loaded back to show", async () => {
    const { result, rounds } = renderVm();
    await scanToReview(result);
    rounds.store.roundError = "Round not found.";

    act(() => result.current.review.save());

    await waitFor(() => expect(result.current.savedRoundFailed).toBe(true));
    expect(result.current.step).toBe("success");
    expect(result.current.savedRound).toBeNull();
    expect(rounds.store.savedScans).toHaveLength(1);
  });

  it("stays on the review with the reason when saving fails", async () => {
    const { result, rounds } = renderVm();
    rounds.store.saveError = "That round could not be saved.";
    await scanToReview(result);

    act(() => result.current.review.save());

    await waitFor(() => expect(result.current.review.error).toBe("That round could not be saved."));
    expect(result.current.step).toBe("review");
    expect(result.current.review.saving).toBe(false);
  });

  it("starting over drops the card, and a failed save with it", async () => {
    const { result, rounds } = renderVm();
    rounds.store.saveError = "That round could not be saved.";
    await scanToReview(result);
    act(() => result.current.review.save());
    await waitFor(() => expect(result.current.review.error).not.toBeNull());

    act(() => result.current.startOver());

    expect(result.current.step).toBe("upload");
    expect(result.current.review.round).toBeNull();
    expect(result.current.review.error).toBeNull();
    expect(result.current.photo).toBeNull();
  });
});

class HeldPhotoPreparation {
  private readonly held = new Map<File, () => void>();

  constructor() {
    configurePhotoUpload((file) => new Promise((resolve) => this.held.set(file, () => resolve(file))));
  }

  async finish(file: File): Promise<void> {
    await act(async () => this.held.get(file)?.());
  }
}

describe("two photos of one card", () => {
  afterEach(() => configurePhotoUpload(async (file) => file));

  it("reads each photo once and sends both texts with the first photo, as one 18-hole card", async () => {
    const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS });
    act(() => result.current.pickPresetCourse(pebbleBeachSummary));
    act(() => result.current.setCard({ name: "Sam", putts: true, holes: 9 }));
    await pickBoth(result);

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.readPhotos).toEqual([FRONT, BACK]);
    expect(scan.extractRequests).toEqual([{
      photo: FRONT,
      userContext: "my name is Sam. name on score row. row order: score, putts",
      ocrText: TEXTS[FRONT.name],
      secondOcrText: TEXTS[BACK.name],
      courseId: pebbleBeachSummary.id,
      signal: expect.any(AbortSignal),
    }]);
    expect(result.current.review.nine).toBeNull();
    expect(result.current.review.round?.holes).toHaveLength(18);
  });

  it("keeps the 9 picked before the second photo, for when that photo is removed", async () => {
    const { result, scan } = renderVm({ result: nineCard, texts: TEXTS });
    act(() => result.current.setCard({ holes: 9 }));
    await pickBoth(result);

    act(() => result.current.removeSecondPhoto());

    expect(result.current.secondPhoto).toBeNull();
    expect(result.current.photo).toBe(FRONT);
    expect(result.current.card.holes).toBe(9);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.extractRequests[0].userContext).toBe("no putts recorded. 9 holes played");
    expect(scan.extractRequests[0]).not.toHaveProperty("secondOcrText");
  });

  it("waits for a photo still being read instead of reading it again", async () => {
    const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS, holdReads: true });
    await pickBoth(result);

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    expect(scan.extractRequests).toHaveLength(0);
    act(() => scan.finishReads());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.readPhotos).toEqual([FRONT, BACK]);
    expect(scan.extractRequests).toHaveLength(1);
  });

  it.each(["nothing", "throws"] as const)(
    "reads a photo exactly once more when its early read had failed (%s)",
    async (failure) => {
      const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS, earlyReads: { [BACK.name]: failure } });
      await pickBoth(result);
      await waitFor(() => expect(timesRead(scan, BACK)).toBe(1));
      await act(async () => {});

      act(() => result.current.extract());

      await waitFor(() => expect(result.current.step).toBe("review"));
      expect(timesRead(scan, FRONT)).toBe(1);
      expect(timesRead(scan, BACK)).toBe(2);
      expect(scan.extractRequests[0].secondOcrText).toBe(TEXTS[BACK.name]);
    },
  );

  it.each(["nothing", "throws"] as const)(
    "reads a photo exactly once more when its early read fails after Read card (%s)",
    async (failure) => {
      const { result, scan } = renderVm({
        result: scannedCard, texts: TEXTS, holdReads: true, earlyReads: { [BACK.name]: failure },
      });
      await pickBoth(result);
      act(() => result.current.extract());
      await waitFor(() => expect(result.current.step).toBe("processing"));

      act(() => scan.finishReads());
      await waitFor(() => expect(timesRead(scan, BACK)).toBe(2));
      act(() => scan.finishReads());

      await waitFor(() => expect(result.current.step).toBe("review"));
      expect(timesRead(scan, FRONT)).toBe(1);
      expect(timesRead(scan, BACK)).toBe(2);
      expect(scan.extractRequests).toHaveLength(1);
    },
  );

  it("doesn't pay again for a photo read on the second try", async () => {
    const { result, scan } = renderVm({
      players: twoGolfersNine, texts: TEXTS, earlyReads: { [FRONT.name]: "throws", [BACK.name]: "nothing" },
    });
    await pickBoth(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("player"));
    expect(scan.readPhotos).toHaveLength(4);

    act(() => result.current.selectPlayer(2));
    act(() => result.current.confirmPlayer());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.readPhotos).toHaveLength(4);
    expect(scan.extractRequests).toHaveLength(2);
    expect(scan.extractRequests[1]).toMatchObject({
      userContext: "no putts recorded. I am player 2",
      ocrText: TEXTS[FRONT.name],
      secondOcrText: TEXTS[BACK.name],
    });
  });

  it("shows why a photo couldn't be read, sends no scan, and keeps the other photo's text", async () => {
    const { result, scan } = renderVm({
      result: scannedCard, texts: TEXTS, earlyReads: { [FRONT.name]: "nothing" },
      unreadPhotos: { [FRONT.name]: "Too much text." },
    });
    await pickBoth(result);

    act(() => result.current.extract());

    await waitFor(() => expect(result.current.error).toBe("Too much text."));
    expect(result.current.step).toBe("upload");
    expect(result.current.photo).toBe(FRONT);
    expect(result.current.secondPhoto).toBe(BACK);
    expect(namedPhotos(result)).toEqual([1]);
    expect(result.current.report.photos).toBe(1);
    expect(scan.extractRequests).toHaveLength(0);

    await pick(result, photo());
    expect(result.current.error).toBeNull();
    expect(namedPhotos(result)).toEqual([]);
    expect(result.current.report.available).toBe(false);
    act(() => result.current.extract());
    await waitFor(() => expect(scan.readPhotos).toHaveLength(4));
    expect(timesRead(scan, BACK)).toBe(1);
  });

  it("cancelling while the photos are read sends nothing and keeps both", async () => {
    const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS, holdReads: true });
    await pickBoth(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));

    act(() => result.current.cancelRead());

    await waitFor(() => expect(result.current.step).toBe("upload"));
    await act(async () => scan.finishReads());
    expect(scan.extractRequests).toHaveLength(0);
    expect(result.current.photo).toBe(FRONT);
    expect(result.current.secondPhoto).toBe(BACK);
    expect(result.current.error).toBeNull();
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.readPhotos).toEqual([FRONT, BACK]);
  });

  it("doesn't start a second try once the read is cancelled", async () => {
    const { result, scan } = renderVm({
      result: scannedCard, texts: TEXTS, holdReads: true, earlyReads: { [BACK.name]: "throws" },
    });
    await pickBoth(result);
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    act(() => result.current.cancelRead());
    await waitFor(() => expect(result.current.step).toBe("upload"));

    await act(async () => scan.finishReads());

    expect(scan.readPhotos).toEqual([FRONT, BACK]);
  });

  it("shares one second try between a cancelled read and the next", async () => {
    const { result, scan } = renderVm({
      result: scannedCard, texts: TEXTS, holdReads: true, earlyReads: { [BACK.name]: "throws" },
    });
    await pickBoth(result);
    act(() => result.current.extract());
    act(() => scan.finishReads());
    await waitFor(() => expect(timesRead(scan, BACK)).toBe(2));
    act(() => result.current.cancelRead());
    await waitFor(() => expect(result.current.step).toBe("upload"));

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    act(() => scan.finishReads());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(timesRead(scan, BACK)).toBe(2);
    expect(scan.extractRequests).toHaveLength(1);
  });

  it("shows why a shared second try failed instead of paying for a third", async () => {
    const { result, scan } = renderVm({
      result: scannedCard, texts: TEXTS, holdReads: true, earlyReads: { [BACK.name]: "throws" },
      unreadPhotos: { [BACK.name]: "Too much text." },
    });
    await pickBoth(result);
    act(() => result.current.extract());
    act(() => scan.finishReads());
    await waitFor(() => expect(timesRead(scan, BACK)).toBe(2));
    act(() => result.current.cancelRead());
    await waitFor(() => expect(result.current.step).toBe("upload"));

    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("processing"));
    await act(async () => scan.finishReads());
    await act(async () => scan.finishReads());

    await waitFor(() => expect(result.current.error).toBe("Too much text."));
    expect(timesRead(scan, BACK)).toBe(2);
    expect(scan.extractRequests).toHaveLength(0);
  });

  it("never reads a photo again just because the golfer left the page and came back", async () => {
    const doubles = fakes({ result: scannedCard, texts: TEXTS, earlyReads: { [FRONT.name]: "throws", [BACK.name]: "throws" } });
    const Session = wrapperFor(newClient());
    let onPage = true;
    const { result, rerender } = renderHook(() => useScanPageViewModel("user-1", doubles.repositories), {
      wrapper: ({ children }) => <Session>{onPage ? children : null}</Session>,
    });
    await pickBoth(result);
    await waitFor(() => expect(doubles.scan.readPhotos).toHaveLength(2));
    await act(async () => {});

    onPage = false;
    rerender();
    onPage = true;
    rerender();
    act(() => result.current.extract());

    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(doubles.scan.readPhotos).toEqual([FRONT, BACK, FRONT, BACK]);
  });

  it("keeps both photos when they are replaced at the same moment, and drops the replaced ones", async () => {
    const held = new HeldPhotoPreparation();
    const { result } = renderVm();
    const [lateFront, lateBack] = [photo(), photo()];
    act(() => result.current.pickPhoto(lateFront));
    act(() => result.current.pickSecondPhoto(lateBack));
    act(() => result.current.pickPhoto(FRONT));
    act(() => result.current.pickSecondPhoto(BACK));

    await held.finish(BACK);
    await held.finish(FRONT);
    await held.finish(lateFront);
    await held.finish(lateBack);

    expect(result.current.photo).toBe(FRONT);
    expect(result.current.secondPhoto).toBe(BACK);
  });

  it("removing the first photo leaves the second as the only one, and drops a photo still being prepared", async () => {
    const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS });
    await pickBoth(result);
    const held = new HeldPhotoPreparation();
    const late = photo();
    act(() => result.current.pickSecondPhoto(late));

    act(() => result.current.removePhoto());
    await held.finish(late);

    expect(result.current.photo).toBe(BACK);
    expect(result.current.secondPhoto).toBeNull();
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.extractRequests[0]).toMatchObject({ photo: BACK, ocrText: TEXTS[BACK.name] });
    expect(scan.readPhotos).toEqual([FRONT, BACK]);
  });

  it("drops the reply for a photo replaced while it was being read", async () => {
    const { result, scan } = renderVm({ result: scannedCard, texts: TEXTS, holdExtract: true });
    await pickBoth(result);
    act(() => result.current.extract());
    await waitFor(() => expect(scan.extractRequests).toHaveLength(1));
    const replacement = photo();
    await pickSecond(result, replacement);

    act(() => scan.finishExtract());

    await waitFor(() => expect(result.current.step).toBe("upload"));
    expect(result.current.review.round).toBeNull();
    expect(result.current.secondPhoto).toBe(replacement);
  });

  it("starting over and entering by hand drop both photos", async () => {
    const { result } = renderVm();
    await pickBoth(result);
    act(() => result.current.startOver());
    expect([result.current.photo, result.current.secondPhoto]).toEqual([null, null]);

    await pickBoth(result);
    act(() => result.current.setMode("manual"));
    expect([result.current.photo, result.current.secondPhoto]).toEqual([null, null]);
  });

  it("replacing the photo the scan couldn't use reads only the new one", async () => {
    const { result, scan, reports } = renderVm({ result: scannedCard, text: "HOLE 1 2 3", unreadCard: SECOND_PHOTO_UNREAD });
    await failToRead(result);
    expect(namedPhotos(result)).toEqual([2]);
    await act(async () => result.current.report.submit());
    expect(reports.attempts.map(({ image }) => image.size)).toEqual([BACK.size]);

    const replacement = photo();
    await pickSecond(result, replacement);

    expect(result.current.error).toBeNull();
    expect(namedPhotos(result)).toEqual([]);
    expect(result.current.report).toMatchObject({ available: false, status: "idle" });
    scan.cardReadsNextTime();
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.step).toBe("review"));
    expect(scan.readPhotos).toEqual([FRONT, BACK, replacement]);
    expect(scan.extractRequests).toHaveLength(2);
  });

  it("reports two photos that failed on their own, each with its own reason", async () => {
    const { result, reports } = renderVm({
      result: scannedCard,
      unreadPhotos: { [FRONT.name]: refusedWith("Too large.", 413), [BACK.name]: refusedWith("Too much text.", 422) },
    });
    await failToRead(result);

    expect(result.current.photoFailures.map(({ photo: number, message }) => [number, message])).toEqual([
      [1, "Too large."], [2, "Too much text."],
    ]);
    await act(async () => result.current.report.submit());
    expect(reports.attempts.map(({ image, failure }) => [image.size, failure.http_status])).toEqual([
      [FRONT.size, 413], [BACK.size, 422],
    ]);
  });

  it("reports both photos of a pair that doesn't go together, under different keys", async () => {
    const { result, reports } = renderVm({ texts: TEXTS, unreadCard: TWO_FRONTS });
    await failToRead(result);

    await act(async () => result.current.report.submit());

    expect(reports.attempts.map(({ image }) => image.size)).toEqual([FRONT.size, BACK.size]);
    expect(new Set(reports.attempts.map(({ retryKey }) => retryKey)).size).toBe(2);
  });

  it("names only the photo that failed when the other met the scan limit", async () => {
    const { result } = renderVm({
      result: scannedCard,
      unreadPhotos: { [FRONT.name]: refusedWith("Scan limit reached.", 429), [BACK.name]: refusedWith("Too much text.", 422) },
    });
    await failToRead(result);

    expect(result.current.error).toBe("Too much text.");
    expect(namedPhotos(result)).toEqual([2]);
    expect(result.current.report.photos).toBe(1);
  });

  it.each([
    ["the scan limit", { unreadPhotos: { [BACK.name]: refusedWith("Scan limit reached.", 429) } }],
    ["a failure the server pins on no photo", { texts: TEXTS, extractError: "We couldn't scan this scorecard." }],
  ])("%s names no photo and offers no report", async (_what, seed) => {
    const { result } = renderVm({ result: scannedCard, text: "HOLE 1 2 3", earlyReads: { [BACK.name]: "nothing" }, ...seed });
    await failToRead(result);

    expect(namedPhotos(result)).toEqual([]);
    expect(result.current.report.available).toBe(false);
  });

  it("a report still being sent for a replaced photo says nothing about the next failure", async () => {
    const { result, reports } = renderVm({ text: "HOLE 1 2 3", unreadCard: SECOND_PHOTO_UNREAD });
    await failToRead(result);
    await act(async () => result.current.report.submit());

    await pickSecond(result, photo());
    act(() => result.current.extract());
    await waitFor(() => expect(result.current.report.available).toBe(true));
    await act(async () => reports.saveNext());

    expect(result.current.report.status).toBe("idle");
    await act(async () => result.current.report.submit());
    expect(new Set(reports.attempts.map(({ retryKey }) => retryKey)).size).toBe(2);
  });

  it("removing either photo after a failure leaves no photo named and nothing to report", async () => {
    for (const remove of ["removePhoto", "removeSecondPhoto"] as const) {
      const { result } = renderVm({ texts: TEXTS, unreadCard: SECOND_PHOTO_UNREAD });
      await failToRead(result);

      act(() => result.current[remove]());

      expect(result.current.error).toBeNull();
      expect(namedPhotos(result)).toEqual([]);
      expect(result.current.report.available).toBe(false);
    }
  });
});
