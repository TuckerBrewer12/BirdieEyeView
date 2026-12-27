import { afterEach, describe, expect, it, vi } from "vitest";
import { scanReportRepository } from "../scanReportRepository";
import { failedScanAttempt, photoFailuresOf, photoReadFailure, readScanFailure, ScanFailedError } from "@/lib/scanReports";
import { USER_FACING_ERRORS } from "@/lib/userFacingErrors";

const REPORT_NOT_SAVED = USER_FACING_ERRORS.reportNotSaved;
const REPORT_UNAVAILABLE = USER_FACING_ERRORS.reportUnavailable;

class FakeReportTransport {
  readonly requests: RequestInit[] = [];
  status = 200;
  payload: unknown = { status: "saved" };
  offline = false;

  constructor() {
    vi.stubGlobal("fetch", this.send);
  }

  send: typeof fetch = async (_url, options) => {
    this.requests.push(options ?? {});
    if (this.offline) throw new Error("private-host.internal");
    return Response.json(this.payload, { status: this.status });
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

function attempt() {
  return failedScanAttempt(new File(["failed image"], "alice-private.png", { type: "image/png" }), {
    category: "unreadable_scores", stage: "parse", http_status: 422,
  });
}

describe("anonymous report transport", () => {
  it("sends only allowlisted metadata and a generically named image without credentials or referrer", async () => {
    const transport = new FakeReportTransport();
    const failed = attempt();
    await scanReportRepository.submit(failed);
    const request = transport.requests[0];
    expect(request.credentials).toBe("omit");
    expect(request.referrerPolicy).toBe("no-referrer");
    expect(new Headers(request.headers).has("authorization")).toBe(false);
    const form = request.body as FormData;
    expect([...form.keys()]).toEqual(["file", "metadata"]);
    const file = form.get("file") as File;
    expect(file.name).toBe("scorecard.png");
    expect(file.size).toBe(failed.image.size);
    const contents = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.readAsText(file);
    });
    expect(contents).toBe("failed image");
    expect(JSON.parse(form.get("metadata") as string)).toEqual({
      schema_version: 1, retry_key: failed.retryKey,
      category: "unreadable_scores", stage: "parse", http_status: 422,
    });
    expect("name" in failed.image).toBe(false);
  });

  it("sends the reason and holes when the failure has one", async () => {
    const transport = new FakeReportTransport();
    const failure = { category: "unreadable_scores", stage: "parse", http_status: 422, reason: "HOLES_NOT_READ", holes: [2, 7] } as const;
    const failed = failedScanAttempt(new File(["failed image"], "card.png", { type: "image/png" }), failure);
    await scanReportRepository.submit(failed);
    const form = transport.requests[0].body as FormData;
    expect(JSON.parse(form.get("metadata") as string)).toEqual({ schema_version: 1, retry_key: failed.retryKey, ...failure });
  });

  it("never sends which photos failed, because the report route refuses unknown fields", async () => {
    const transport = new FakeReportTransport();
    const failure = { category: "unreadable_scores", stage: "parse", http_status: 422, reason: "TWO_FRONT_NINES", holes: [] } as const;
    const failed = failedScanAttempt(new File(["failed image"], "card.png", { type: "image/png" }), { ...failure, photos: [1, 2] });
    await scanReportRepository.submit(failed);
    const form = transport.requests[0].body as FormData;
    expect(JSON.parse(form.get("metadata") as string)).toEqual({ schema_version: 1, retry_key: failed.retryKey, ...failure });
  });

  it("does not claim success without a saved acknowledgement", async () => {
    const transport = new FakeReportTransport();
    transport.payload = { status: "queued" };
    await expect(scanReportRepository.submit(attempt())).rejects.toThrow(REPORT_NOT_SAVED);
  });

  it("makes missing storage explicit and never echoes server details", async () => {
    const transport = new FakeReportTransport();
    transport.status = 503;
    transport.payload = { code: "report_storage_unavailable", detail: "secret-user@example.com" };
    await expect(scanReportRepository.submit(attempt())).rejects.toThrow(REPORT_UNAVAILABLE);
    transport.payload = { detail: "secret-user@example.com" };
    await expect(scanReportRepository.submit(attempt())).rejects.toThrow(REPORT_NOT_SAVED);
    transport.offline = true;
    await expect(scanReportRepository.submit(attempt())).rejects.toThrow(REPORT_NOT_SAVED);
  });

  it("asks the golfer to wait after too many reports", async () => {
    const transport = new FakeReportTransport();
    transport.status = 429;
    transport.payload = { detail: "rate limited" };
    await expect(scanReportRepository.submit(attempt())).rejects.toThrow(USER_FACING_ERRORS.tooManyReports);
  });
});

describe("failure diagnostics", () => {
  it("copies safe fields without consuming the public error response", async () => {
    const response = Response.json({ detail: "private name", failure: {
      category: "unreadable_scores", stage: "parse", user_id: "secret",
    } }, { status: 422 });
    expect(await readScanFailure(response)).toEqual({ category: "unreadable_scores", stage: "parse", http_status: 422 });
    expect((await response.json()).detail).toBe("private name");
  });

  it("keeps a known reason and its holes, and drops one this app doesn't know", async () => {
    const reply = (failure: object) =>
      Response.json({ failure: { category: "unreadable_scores", stage: "parse", ...failure } }, { status: 422 });
    const plain = { category: "unreadable_scores", stage: "parse", http_status: 422 };
    expect(await readScanFailure(reply({ reason: "HOLE_NOT_READ", holes: [7] }))).toEqual({
      ...plain, reason: "HOLE_NOT_READ", holes: [7],
    });
    expect(await readScanFailure(reply({ reason: "private name", holes: [7] }))).toEqual(plain);
    expect(await readScanFailure(reply({ reason: "HOLE_NOT_READ", holes: ["private name"] }))).toEqual({
      ...plain, reason: "HOLE_NOT_READ", holes: [],
    });
  });

  it("keeps which photos failed, and drops numbers that aren't a photo's", async () => {
    const reply = (photos: unknown) =>
      Response.json({ failure: { category: "unreadable_scores", stage: "parse", photos } }, { status: 422 });
    expect((await readScanFailure(reply([2]))).photos).toEqual([2]);
    expect((await readScanFailure(reply([1, 2]))).photos).toEqual([1, 2]);
    for (const none of [[], [3, "private name"], "2", null]) {
      expect(await readScanFailure(reply(none))).not.toHaveProperty("photos");
    }
  });

  it("treats unknown or malformed diagnostics as a generic HTTP error", async () => {
    for (const response of [
      Response.json({ failure: { category: "secret-user" } }, { status: 500 }),
      new Response("<html>proxy failure</html>", { status: 500 }),
    ]) {
      expect(await readScanFailure(response)).toEqual({ category: "http_error", stage: "unknown", http_status: 500 });
    }
  });
});

describe("which photo failed", () => {
  const failedWith = (failure: Partial<ScanFailedError["failure"]>) =>
    new ScanFailedError("Why.", { category: "http_error", stage: "unknown", http_status: 422, ...failure });

  it.each([400, 413, 422, 500])("a photo's own read refused with %i is that photo's failure", (http_status) => {
    expect(photoReadFailure(2, failedWith({ http_status }))).toMatchObject([{ photo: 2, message: "Why.", about: "photo" }]);
  });

  it.each([
    ["the scan limit", failedWith({ http_status: 429 })],
    ["a signed-out golfer", failedWith({ http_status: 401 })],
    ["the service being down", failedWith({ http_status: 503 })],
    ["a lost connection", failedWith({ category: "network_error", http_status: null })],
    ["a reply cut off", failedWith({ category: "invalid_response", http_status: 200 })],
    ["anything else", new Error("Why.")],
  ])("%s is no photo's failure", (_what, error) => {
    expect(photoReadFailure(1, error)).toEqual([]);
  });

  it("the server's failure names the photos it lists, and none when it lists none", () => {
    expect(photoFailuresOf(failedWith({ photos: [2] })).map(({ photo }) => photo)).toEqual([2]);
    expect(photoFailuresOf(failedWith({}))).toEqual([]);
    expect(photoFailuresOf(new Error("Why."))).toEqual([]);
  });
});
