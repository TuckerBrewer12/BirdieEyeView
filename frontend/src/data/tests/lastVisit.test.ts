import { MutationObserver, QueryClient, type QueryKey } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthState } from "@/context/auth";
import { Round } from "@/domain";
import { populatedRounds } from "@/testing/fixtures/rounds";
import { populatedDashboard } from "@/testing/fixtures/dashboard";
import { configureSessionStorage } from "@/lib/sessionToken";
import { sessionTokenFor } from "@/testing/sessionTokens";
import { configurePreferenceStorage, type PreferenceStorage } from "../devicePreferences";
import { keepLastVisit } from "../lastVisit";
import { roundsChanged } from "../playerCache";
import { queryKeys } from "../queryKeys";

const TOKEN_KEY = "bev_access_token";
const TUCKER: AuthState = { userId: "u-1", name: "Tucker", email: "t@example.com", emailVerified: true };
const AVERY: AuthState = { userId: "u-2", name: "Avery", email: "a@example.com", emailVerified: true };

let device: FakeDevice;

function openApp(shape = "shape-1") {
  const client = new QueryClient();
  return { client, lastVisit: keepLastVisit(client, shape) };
}

async function visit({ client, lastVisit } = openApp(), golfer = TUCKER) {
  device.setItem(TOKEN_KEY, sessionTokenFor(golfer.userId!));
  lastVisit.sessionIs(golfer);
  await client.fetchQuery({ queryKey: queryKeys.rounds(golfer.userId!), queryFn: () => ["round-1"] });
  await vi.advanceTimersByTimeAsync(1000);
  return { client, lastVisit };
}

class FakeDevice implements PreferenceStorage {
  full = false;
  private readonly kept = new Map<string, string>();
  getItem = (key: string) => this.kept.get(key) ?? null;
  removeItem = (key: string) => void this.kept.delete(key);
  setItem = (key: string, value: string) => {
    if (this.full && key !== TOKEN_KEY) throw new Error("QuotaExceededError");
    this.kept.set(key, value);
  };
}

async function answered(client: QueryClient, queryKey: QueryKey, data: unknown) {
  await vi.advanceTimersByTimeAsync(10);
  client.setQueryData(queryKey, data);
  await vi.advanceTimersByTimeAsync(1000);
}

const roundsIn = (client: QueryClient, userId = "u-1") => client.getQueryData(queryKeys.rounds(userId));


describe("keepLastVisit", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    device = new FakeDevice();
    configurePreferenceStorage(device);
    configureSessionStorage(device);
  });
  afterEach(() => {
    vi.useRealTimers();
    configurePreferenceStorage(null);
    configureSessionStorage(null);
  });

  it("opens with the last session and its answers, exact, as old as they are and even if unused for an hour", async () => {
    const { client } = await visit();
    const rounds = populatedRounds.map(Round.fromSummary);
    client.setQueryData(queryKeys.rounds("u-1"), rounds);
    client.setQueryData(queryKeys.dashboard("u-1"), populatedDashboard);
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    await answered(client, queryKeys.user("u-1"), { id: "u-1" });

    const { client: reopened, lastVisit } = openApp();

    expect(lastVisit.session).toEqual(TUCKER);
    expect(roundsIn(reopened)).toStrictEqual(rounds);
    expect(reopened.getQueryData(queryKeys.dashboard("u-1"))).toStrictEqual(populatedDashboard);
    expect(reopened.getQueryCache().find({ queryKey: queryKeys.rounds("u-1") })?.isStaleByTime(30_000)).toBe(true);
  });

  it("saves nothing the edit forms fill in from", async () => {
    const { client } = await visit();
    client.setQueryData(queryKeys.round("round-1"), { id: "round-1" });
    await answered(client, queryKeys.settings("u-1"), { handicap: 12 });

    expect(openApp().client.getQueryCache().getAll().map((query) => query.queryKey)).toEqual([queryKeys.rounds("u-1")]);
  });

  it.each<[string, () => string | void]>([
    ["the token ran out", () => device.setItem(TOKEN_KEY, sessionTokenFor("u-1", -1))],
    ["the token is gone", () => device.removeItem(TOKEN_KEY)],
    ["the token is not one we can read", () => device.setItem(TOKEN_KEY, "a.b.c")],
    ["another account holds the token", () => device.setItem(TOKEN_KEY, sessionTokenFor("u-2"))],
    ["the release changed the data shapes", () => "shape-2"],
    ["what was saved is damaged", () => device.setItem("bev_last_visit", "{not json")],
  ])("opens empty and deletes what was saved when %s", async (_name, change) => {
    await visit();

    const { client, lastVisit } = openApp(change() ?? "shape-1");

    expect(lastVisit.session).toBeNull();
    expect(client.getQueryCache().getAll()).toEqual([]);
    expect(device.getItem("bev_last_visit")).toBeNull();
  });

  it("forgets everything at sign-out, with a save still waiting", async () => {
    const { client, lastVisit } = await visit();
    client.setQueryData(queryKeys.rounds("u-1"), ["round-2"]);

    lastVisit.sessionIs({ userId: null, name: null, email: null, emailVerified: false });
    await vi.advanceTimersByTimeAsync(5000);

    expect(roundsIn(client)).toBeUndefined();
    expect(openApp().lastVisit.session).toBeNull();
  });

  it("clears the previous golfer from memory and storage when another signs in", async () => {
    const app = await visit();
    app.client.setQueryData(queryKeys.round("round-1"), { id: "round-1" });
    app.client.setQueryData(queryKeys.emailVerification("tok"), "verified");

    await visit(app, AVERY);

    expect(roundsIn(app.client, "u-1")).toBeUndefined();
    expect(app.client.getQueryData(queryKeys.round("round-1"))).toBeUndefined();
    expect(app.client.getQueryData(queryKeys.emailVerification("tok"))).toBe("verified");
    expect(device.getItem("bev_last_visit")).not.toContain("u-1");
    expect(openApp().lastVisit.session).toEqual(AVERY);
  });

  it("doesn't save under a token another tab has since replaced", async () => {
    const { client } = await visit();
    device.removeItem("bev_last_visit");
    device.setItem(TOKEN_KEY, sessionTokenFor("u-2"));

    await answered(client, queryKeys.rounds("u-1"), ["round-2"]);

    expect(device.getItem("bev_last_visit")).toBeNull();
  });

  describe("around a change", () => {
    const change = (client: QueryClient, mutationFn: () => Promise<unknown>) =>
      new MutationObserver(client, { mutationFn, onSuccess: () => roundsChanged(client, "u-1") }).mutate();

    it("never reopens with rounds from before it, even if the app closes mid-save", async () => {
      const { client } = await visit();

      void change(client, () => new Promise(() => undefined));
      expect(roundsIn(openApp().client)).toBeUndefined();

      await answered(client, queryKeys.rounds("u-1"), ["round-1"]);
      const reopened = openApp();
      expect(reopened.lastVisit.session).toEqual(TUCKER);
      expect(roundsIn(reopened.client)).toBeUndefined();
    });

    it("saves again once the rounds are read after it", async () => {
      const { client } = await visit();
      await change(client, () => Promise.resolve());
      await vi.advanceTimersByTimeAsync(1000);
      expect(roundsIn(openApp().client)).toBeUndefined();

      await answered(client, queryKeys.rounds("u-1"), ["round-1", "round-2"]);
      expect(roundsIn(openApp().client)).toEqual(["round-1", "round-2"]);
    });

    it("trusts nothing read before a change that failed, which the server may have kept", async () => {
      const { client } = await visit();
      const timesOut = () => new Promise((_, reject) => setTimeout(() => reject(new Error("timed out")), 2000));
      void change(client, timesOut).catch(() => undefined);
      await answered(client, queryKeys.rounds("u-1"), ["round-1"]);
      await vi.advanceTimersByTimeAsync(3000);

      expect(roundsIn(openApp().client)).toBeUndefined();
    });

    it("holds for a tab that never saw it", async () => {
      const firstTab = await visit();
      await change(openApp().client, () => Promise.resolve());

      firstTab.lastVisit.sessionIs(TUCKER);
      await vi.advanceTimersByTimeAsync(1000);

      expect(roundsIn(openApp().client)).toBeUndefined();
    });
  });

  it("drops an answer whose refresh failed", async () => {
    const { client } = await visit();
    const queryFn = () => Promise.reject(new Error("500"));
    await client.fetchQuery({ queryKey: queryKeys.rounds("u-1"), queryFn, retry: false }).catch(() => undefined);
    await answered(client, queryKeys.user("u-1"), { id: "u-1" });

    expect(roundsIn(openApp().client)).toBeUndefined();
  });

  it("drops a visit that crashed the page, so the next open can't crash on it again", async () => {
    const { lastVisit } = await visit();
    lastVisit.pageCrashed();
    lastVisit.sessionIs(TUCKER);
    await vi.advanceTimersByTimeAsync(1000);

    expect(openApp().lastVisit.session).toBeNull();
  });

  it("deletes older figures when the device fills up, and opens as before", async () => {
    const { client } = await visit();
    device.full = true;
    await answered(client, queryKeys.rounds("u-1"), ["round-2"]);

    expect(roundsIn(client)).toEqual(["round-2"]);
    expect(openApp().lastVisit.session).toBeNull();
  });
});
