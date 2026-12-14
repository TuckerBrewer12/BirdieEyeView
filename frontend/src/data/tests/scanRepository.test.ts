import { afterEach, describe, expect, it, vi } from "vitest";
import { PlayerChoiceNeeded } from "@/domain/scan";
import { ScanFailedError } from "@/lib/scanReports";
import { FakeBackend } from "@/testing/fakes/FakeBackend";
import { cardPlayers, twoGolfersNine } from "@/testing/fixtures/scan";
import { scanRepository } from "../scanRepository";

class FakeBackendTransport {
  readonly backend: FakeBackend;

  constructor(backend: FakeBackend) {
    this.backend = backend;
    vi.stubGlobal("fetch", this.send);
  }

  private send: typeof fetch = async (input, init) => {
    const form = init?.body instanceof FormData ? init.body : new FormData();
    const fields = Object.fromEntries([...form.entries()].filter(([, value]) => typeof value === "string"));
    const reply = await this.backend.respond(init?.method ?? "GET", String(input), fields);
    return Response.json(reply.body, { status: reply.status });
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

const photo = new File(["card"], "card.jpg", { type: "image/jpeg" });

function extract(userContext: string) {
  return scanRepository.extract({ photo, userContext, ocrText: "| HOLE | 1 |" });
}

describe("scanRepository.extract", () => {
  it("turns the server's request to choose a player into the players read off the card", async () => {
    new FakeBackendTransport(new FakeBackend({ scanPlayers: twoGolfersNine }));

    const asked = await extract("my name is G. 9 holes played").catch((error: unknown) => error);

    expect(asked).toBeInstanceOf(PlayerChoiceNeeded);
    expect((asked as PlayerChoiceNeeded).players).toEqual(cardPlayers);
  });

  it("reads the picked player's round once one is chosen", async () => {
    const transport = new FakeBackendTransport(new FakeBackend({ scanPlayers: twoGolfersNine }));

    await expect(extract("my name is G. 9 holes played. I am player 2")).resolves.toEqual(twoGolfersNine[1]);
    expect(transport.backend.scanRequests).toEqual([
      { user_context: "my name is G. 9 holes played. I am player 2", ocr_text: "| HOLE | 1 |" },
    ]);
  });

  it("keeps any other failed read a failed scan", async () => {
    new FakeBackendTransport(new FakeBackend({ scan: undefined }));

    const failed = await extract("my name is G").catch((error: unknown) => error);

    expect(failed).toBeInstanceOf(ScanFailedError);
    expect(failed).not.toBeInstanceOf(PlayerChoiceNeeded);
  });
});
