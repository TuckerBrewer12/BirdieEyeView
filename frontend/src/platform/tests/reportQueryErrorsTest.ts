import { close, createTransport, flush, init } from "@sentry/react";
import { MutationObserver, QueryClient, QueryObserver } from "@tanstack/react-query";
import { afterAll, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { HttpError, USER_FACING_ERRORS } from "@/lib/userFacingErrors";
import { monitoringOptions } from "../monitoring";
import { loadMonitoring, whenMonitoring } from "../monitoringLoader";
import { reportQueryErrors } from "../reportQueryErrors";

const env = { VITE_SENTRY_DSN: "https://key@o1.ingest.sentry.io/2" };
let sent: string[] = [];

beforeAll(async () => {
  loadMonitoring(env);
  await new Promise<void>((loaded) => whenMonitoring(() => loaded()));
  init({
    ...monitoringOptions(env)!,
    integrations: [],
    transport: () =>
      createTransport({ recordDroppedEvent: () => undefined }, async ({ body }) => {
        sent.push(typeof body === "string" ? body : new TextDecoder().decode(body));
        return { statusCode: 200 };
      }),
  });
});

beforeEach(() => {
  sent = [];
});

afterAll(() => close());

function watchedClient(retry = 0): QueryClient {
  const client = new QueryClient({ defaultOptions: { queries: { retry, retryDelay: 0 } } });
  reportQueryErrors(client);
  return client;
}

async function eventsAfter(run: () => Promise<unknown>): Promise<string[]> {
  await run().catch(() => undefined);
  await flush(2000);
  return sent;
}

const load = (client: QueryClient, error: Error) =>
  client.fetchQuery({ queryKey: ["round"], retry: client.getDefaultOptions().queries?.retry, queryFn: () => Promise.reject(error) });

const save = (client: QueryClient, error: Error) =>
  new MutationObserver(client, { mutationFn: () => Promise.reject(error) }).mutate();

describe("reportQueryErrors", () => {
  it("reports a code bug once when a page's data can't be read, even after a retry", async () => {
    const events = await eventsAfter(() => load(watchedClient(1), new TypeError("round.holes is undefined")));
    expect(events).toHaveLength(1);
    expect(events[0]).toContain("round.holes is undefined");
  });

  it("reports a code bug in reading a good answer once, however many parts of the page watch it", async () => {
    const client = watchedClient();
    const watch = () =>
      new QueryObserver<null, Error, number>(client, {
        queryKey: ["requests"],
        queryFn: () => Promise.resolve(null),
        select: (pending) => (pending as unknown as number[]).length,
      }).subscribe(() => undefined);
    const stop = [watch(), watch()];
    const events = await eventsAfter(async () => {
      await client.refetchQueries();
      await client.refetchQueries();
    });
    stop.forEach((unsubscribe) => unsubscribe());
    expect(events).toHaveLength(1);
    expect(events[0]).toContain("TypeError");
  });

  it("reports a code bug in reading an answer the app already has, when a page opens or moves to it", async () => {
    const client = watchedClient();
    client.setQueryData(["round", 1], null);
    client.setQueryData(["round", 2], [4]);
    client.setQueryData(["round", 3], null);
    const reading = (id: number) => ({
      queryKey: ["round", id],
      queryFn: () => Promise.resolve([4]),
      staleTime: Infinity,
      select: (holes: number[] | null) => holes!.length,
    });
    const events = await eventsAfter(async () => {
      new QueryObserver<number[] | null, Error, number>(client, reading(1)).subscribe(() => undefined)();
      const moving = new QueryObserver<number[] | null, Error, number>(client, reading(2));
      const stop = moving.subscribe(() => undefined);
      moving.getOptimisticResult(client.defaultQueryOptions(reading(3)) as never);
      moving.setOptions(reading(3));
      stop();
    });
    expect(events).toHaveLength(2);
    events.forEach((event) => expect(event).toContain("TypeError"));
  });

  it("reports a code bug that stops a save", async () => {
    const events = await eventsAfter(() => save(watchedClient(), new RangeError("Invalid time value")));
    expect(events).toHaveLength(1);
    expect(events[0]).toContain("Invalid time value");
  });

  it.each([
    ["a refused request", new HttpError(422, "Bad score")],
    ["a server error the API already reports", new HttpError(500, USER_FACING_ERRORS.request)],
    ["a lost connection", new Error(USER_FACING_ERRORS.request)],
    ["a cancelled request", new DOMException("Aborted", "AbortError")],
  ])("stays quiet for %s", async (_name, error) => {
    const client = watchedClient();
    expect(await eventsAfter(() => load(client, error))).toEqual([]);
    expect(await eventsAfter(() => save(client, error))).toEqual([]);
  });
});
