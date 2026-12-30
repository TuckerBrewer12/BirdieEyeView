import { vi } from "vitest";

type StorageFault = "none" | "read" | "write";

export class FakeBrowserTab {
  reloads = 0;
  private readonly kept = new Map<string, string>();
  private fault: StorageFault = "none";

  install(): this {
    vi.stubGlobal("location", { reload: () => void (this.reloads += 1) });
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
