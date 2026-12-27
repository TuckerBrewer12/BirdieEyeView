import { describe, expect, it } from "vitest";
import { keepAppShell } from "../appShell";

class FakeWorkers {
  readonly registered: [string | URL, RegistrationOptions | undefined][] = [];
  register = (url: string | URL, options?: RegistrationOptions) => {
    this.registered.push([url, options]);
    return Promise.reject<ServiceWorkerRegistration>(new Error("blocked"));
  };
}

describe("keepAppShell", () => {
  it("asks the browser to check the worker with the server, not its cache", () => {
    const workers = new FakeWorkers();
    keepAppShell("production", false, workers);
    expect(workers.registered).toEqual([["/sw.js", { updateViaCache: "none" }]]);
  });

  it.each([
    ["the phone apps", "production", true],
    ["the phone apps' build", "native", false],
    ["browser tests and development", "development", false],
  ])("does nothing in %s", (_name, mode, native) => {
    const workers = new FakeWorkers();
    keepAppShell(mode, native, workers);
    expect(workers.registered).toEqual([]);
  });

  it("does nothing in a browser without workers", () => {
    expect(() => keepAppShell("production", false, null)).not.toThrow();
  });
});
