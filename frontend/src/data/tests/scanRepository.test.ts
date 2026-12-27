import { describe, expect, it } from "vitest";
import { PlayerChoiceNeeded } from "@/domain/scan";
import { ScanFailedError } from "@/lib/scanReports";
import { FakeBackend } from "@/testing/fakes/FakeBackend";
import { FakeBackendScanClient } from "@/testing/fakes/FakeBackendScanClient";
import { cardPlayers, scannedCard, twoGolfersNine } from "@/testing/fixtures/scan";
import { createScanRepository } from "../scanRepository";

const photo = new File(["card"], "card.jpg", { type: "image/jpeg" });

function extract(client: FakeBackendScanClient, userContext: string) {
  return createScanRepository(client).extract({ photo, userContext, ocrText: "| HOLE | 1 |" });
}

describe("scanRepository.extract", () => {
  it("turns the server's request to choose a player into the players read off the card", async () => {
    const client = new FakeBackendScanClient(new FakeBackend({ scanPlayers: twoGolfersNine }));

    const asked = await extract(client, "my name is G. 9 holes played").catch((error: unknown) => error);

    expect(asked).toBeInstanceOf(PlayerChoiceNeeded);
    expect((asked as PlayerChoiceNeeded).players).toEqual(cardPlayers);
  });

  it("reads the picked player's round once one is chosen", async () => {
    const client = new FakeBackendScanClient(new FakeBackend({ scanPlayers: twoGolfersNine }));

    await expect(extract(client, "my name is G. 9 holes played. I am player 2")).resolves.toEqual(twoGolfersNine[1]);
    expect(client.backend.scanRequests).toEqual([
      { user_context: "my name is G. 9 holes played. I am player 2", ocr_text: "| HOLE | 1 |" },
    ]);
  });

  it("sends one photo with its text and nothing else about photos", async () => {
    const client = new FakeBackendScanClient(new FakeBackend({ scan: scannedCard }));

    await extract(client, "my name is G");

    expect(client.forms).toEqual([{ file: photo, user_context: "my name is G", ocr_text: "| HOLE | 1 |" }]);
  });

  it("sends two photos as the first photo and both texts", async () => {
    const client = new FakeBackendScanClient(new FakeBackend({ scan: scannedCard }));

    await createScanRepository(client).extract({
      photo, userContext: "", ocrText: "| HOLE | 1 |", secondOcrText: "| HOLE | 10 |", courseId: "course-1",
    });

    expect(client.forms).toEqual([
      { file: photo, course_id: "course-1", ocr_text: "| HOLE | 1 |", second_ocr_text: "| HOLE | 10 |" },
    ]);
  });

  it("keeps any other failed read a failed scan", async () => {
    const client = new FakeBackendScanClient(new FakeBackend({ scan: undefined }));

    const failed = await extract(client, "my name is G").catch((error: unknown) => error);

    expect(failed).toBeInstanceOf(ScanFailedError);
    expect(failed).not.toBeInstanceOf(PlayerChoiceNeeded);
  });
});
