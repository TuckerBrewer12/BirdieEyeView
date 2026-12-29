import { vi } from "vitest";

type StorageFault = "none" | "read" | "write";

export class FakeBrowserTab {
  reloads = 0;
  siteIsUp = true;
  readonly location = { pathname: "/", reload: () => void (this.reloads += 1) };
  private readonly kept = new Map<string, string>();
  private fault: StorageFault = "none";

  install(): this {
    vi.stubGlobal("location", this.location);
    vi.stubGlobal("fetch", async () => new Response(null, { status: this.siteIsUp ? 200 : 502 }));
    vi.stubGlobal("sessionStorage", {
      getItem: (key: string) => {
        if (this.fault === "read") throw new DOMException("denied", "SecurityError");
        return this.kept.get(key) ?? null;
      },
      setItem: (key: string, value: string) => {
        if (this.fault === "write") throw new DOMException("full", "QuotaExceededError");
        this.kept.set(key, value);
      },
    });
    return this;
  }

  failStorage(fault: Exclude<StorageFault, "none">): this {
    this.fault = fault;
    return this;
  }

  restore(): void {
    vi.unstubAllGlobals();
  }
}
