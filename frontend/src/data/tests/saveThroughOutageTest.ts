import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Round } from "@/domain";
import { roundsRepository } from "@/pages/rounds/roundsRepository";
import { halfMoonBayRound } from "@/testing/fixtures/roundDetails";
import { LONGEST_SAVE_OUTAGE_MS } from "../throughOutage";
import { userRepository } from "../userRepository";

const round = Round.detailFromDto(halfMoonBayRound);
const edits = { holes: {}, teeBox: "White", course: { status: "picking" } } as const;

let writes: string[];
let site: "up" | "gateway error" | "unreachable";
let answer: () => Response;

beforeEach(() => {
  vi.useFakeTimers();
  writes = [];
  site = "up";
  answer = () => Response.json(halfMoonBayRound);
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const isWrite = init?.method !== "GET";
    if (isWrite) writes.push(`${init?.method} ${url.replace(/.*\/api/, "")} ${String(init?.body)}`);
    if (site === "unreachable") throw new TypeError("Failed to fetch");
    if (site === "gateway error") return new Response("<html>", { status: 502 });
    return isWrite ? answer() : Response.json({ status: "ok", database: true });
  });
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const saves = {
  "round edit": (signal?: AbortSignal): Promise<unknown> => roundsRepository.saveRound(round, edits, signal),
  "settings change": (): Promise<unknown> => userRepository.updateUser("user-1", { handicap: 9.5 }),
};

describe.each(Object.keys(saves) as Array<keyof typeof saves>)("saving a %s while the server is away", (kind) => {
  it.each(["gateway error", "unreachable"] as const)("sends the same change once the server is back, after a %s", async (outage) => {
    site = outage;
    const saved = saves[kind]();
    await vi.advanceTimersByTimeAsync(8_000);
    expect(writes).toHaveLength(1);

    site = "up";
    await vi.advanceTimersByTimeAsync(4_000);
    await saved;

    expect(writes).toHaveLength(2);
    expect(writes[1]).toBe(writes[0]);
  });

  it("gives the error back when the server stays away", async () => {
    site = "unreachable";
    const saved = expect(saves[kind]()).rejects.toThrow("Please try again");

    await vi.advanceTimersByTimeAsync(LONGEST_SAVE_OUTAGE_MS + 5_000);

    await saved;
    expect(writes).toHaveLength(1);
  });

  it.each([400, 404, 422, 500])("doesn't send it again after a %i, which is an answer", async (status) => {
    answer = () => Response.json({ detail: "no" }, { status });

    await expect(saves[kind]()).rejects.toThrow();

    expect(writes).toHaveLength(1);
  });
});

it("never sends a round edit again once the golfer cancels", async () => {
  site = "unreachable";
  const cancel = new AbortController();
  const saved = expect(saves["round edit"](cancel.signal)).rejects.toThrow();
  await vi.advanceTimersByTimeAsync(500);

  cancel.abort();
  await saved;
  site = "up";
  await vi.advanceTimersByTimeAsync(LONGEST_SAVE_OUTAGE_MS);

  expect(writes).toHaveLength(1);
});
