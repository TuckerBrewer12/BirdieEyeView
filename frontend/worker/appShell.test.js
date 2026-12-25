import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { beforeEach, describe, expect, it } from "vitest";

const ORIGIN = "https://app.test";
const source = (file) => readFileSync(path.join(import.meta.dirname, file), "utf8");
const pathOf = (request) => new URL(request.url ?? request, ORIGIN).pathname;

class FakeCaches {
  stores = new Map();
  open = async (name) => {
    if (!this.stores.has(name)) this.stores.set(name, new Map());
    const store = this.stores.get(name);
    return {
      match: async (request) => store.get(pathOf(request))?.clone(),
      put: async (request, response) => void store.set(pathOf(request), response),
      delete: async (request) => store.delete(pathOf(request)),
    };
  };
  keys = async () => [...this.stores.keys()];
  delete = async (name) => this.stores.delete(name);
  match = async (request) => {
    for (const store of this.stores.values()) if (store.has(pathOf(request))) return store.get(pathOf(request)).clone();
  };
}

class FakeSite {
  files = {};
  down = false;
  asked = [];
  answeredAt = Date.now();
  deploy(...assets) {
    this.files = Object.fromEntries(assets.map((file) => [file, `code of ${file}`]));
    this.files["/index.html"] = assets.map((file) => `<script src="${file}">`).join("");
    return assets;
  }
  fetch = async (request) => {
    const asked = pathOf(request);
    this.asked.push(asked);
    if (this.down) throw new TypeError("Failed to fetch");
    const body = this.files[asked] ?? (asked.startsWith("/assets/") ? undefined : this.files["/index.html"]);
    return new Response(body ?? "Not Found", { status: body ? 200 : 404, headers: { date: new Date(this.answeredAt).toUTCString() } });
  };
}

class FakeBrowser {
  caches = new FakeCaches();
  site = new FakeSite();
  removed = false;

  async run(script, release) {
    const handlers = {};
    const self = {
      location: { origin: ORIGIN },
      addEventListener: (type, handler) => (handlers[type] = handler),
      skipWaiting: async () => undefined,
      registration: { unregister: async () => (this.removed = true) },
    };
    vm.runInNewContext(script, { self, caches: this.caches, fetch: this.site.fetch, URL, Response, RELEASE: release });
    const settle = async (type) => {
      const waits = [];
      handlers[type]({ waitUntil: (work) => waits.push(work) });
      await Promise.all(waits);
    };
    await settle("install");
    await settle("activate");
    this.handlers = handlers;
  }

  install = (id, files) => this.run(source("appShell.js"), { id, files });

  async get(url, { mode = "cors", method = "GET", cache = "default" } = {}) {
    let answer = null;
    const waits = [];
    this.handlers.fetch?.({
      request: { url: new URL(url, ORIGIN).href, mode, method, cache },
      respondWith: (reply) => (answer = reply),
      waitUntil: (work) => waits.push(work),
    });
    const body = answer && (await answer).text();
    await Promise.all(waits);
    return body;
  }

  open = (url) => this.get(url, { mode: "navigate" });
  reload = (url) => this.get(url, { mode: "navigate", cache: "no-cache" });
}

describe("the app shell worker", () => {
  let browser;
  let site;
  beforeEach(async () => {
    browser = new FakeBrowser();
    site = browser.site;
    await browser.install("one", site.deploy("/assets/index-1.js", "/assets/rounds-1.js"));
  });

  it("opens any page of the app with nothing from the network", async () => {
    site.down = true;

    expect(await browser.open("/rounds/r1?from=home")).toContain("index-1.js");
    expect(await browser.get("/assets/index-1.js")).toBe("code of /assets/index-1.js");
  });

  it.each([
    ["the API", "/api/auth/me", {}],
    ["an API address opened as a page", "/api/docs", { mode: "navigate" }],
    ["another origin", "https://api.test/assets/index-1.js", {}],
    ["a file opened as a page", "/og-image.png", { mode: "navigate" }],
    ["a picture", "/hero/physical-card.webp", {}],
    ["a post", "/rounds", { mode: "navigate", method: "POST" }],
  ])("leaves %s alone", async (_name, url, request) => {
    expect(await browser.get(url, request)).toBeNull();
  });

  it("opens the new release once it is kept, reusing files that didn't change", async () => {
    site.asked = [];
    await browser.install("two", site.deploy("/assets/index-2.js", "/assets/rounds-1.js"));

    expect(site.asked).toEqual(["/assets/index-2.js", "/index.html"]);
    expect(await browser.open("/")).toContain("index-2.js");
  });

  it("still serves a tab open on the previous release, and drops the one before that", async () => {
    await browser.install("two", site.deploy("/assets/index-2.js"));
    expect(await browser.get("/assets/rounds-1.js")).toBe("code of /assets/rounds-1.js");

    await browser.install("three", site.deploy("/assets/index-3.js"));
    expect(await browser.get("/assets/rounds-1.js")).toBe("Not Found");
    expect(await browser.get("/assets/index-2.js")).toBe("code of /assets/index-2.js");
  });

  it("refuses to keep a page from another release than its files, and leaves nothing behind", async () => {
    site.deploy("/assets/index-2.js", "/assets/index-3.js");
    await expect(browser.install("two", ["/assets/index-2.js"])).rejects.toThrow("another release");
    expect(await browser.caches.keys()).toEqual(["app-shell-one"]);
    expect(await browser.open("/")).toContain("index-1.js");
  });

  it("goes back to the network when a file of its own is gone from everywhere", async () => {
    (await browser.caches.open("app-shell-one")).delete("/assets/rounds-1.js");
    site.deploy("/assets/index-2.js");

    expect(await browser.get("/assets/rounds-1.js")).toBe("Not Found");
    expect(await browser.open("/")).toContain("index-2.js");
  });

  it("opens a new release from the network when its worker never arrives, so no release is kept for good", async () => {
    site.deploy("/assets/index-2.js");
    expect(await browser.open("/")).toContain("index-1.js");
    expect(await browser.open("/")).toContain("index-2.js");

    site.down = true;
    expect(await browser.open("/")).toContain("index-1.js");
  });

  it("gets the new release at once when the golfer reloads", async () => {
    site.deploy("/assets/index-2.js");
    expect(await browser.reload("/")).toContain("index-2.js");

    site.down = true;
    expect(await browser.reload("/")).toContain("index-1.js");
  });

  it("asks the server first when it last checked over two weeks ago, unless the server can't be reached", async () => {
    site.answeredAt -= 15 * 24 * 60 * 60_000;
    await browser.open("/");
    site.down = true;
    expect(await browser.open("/")).toContain("index-1.js");

    site.down = false;
    site.deploy("/assets/index-2.js");
    expect(await browser.open("/")).toContain("index-2.js");
  });

  it("opens from the network when the browser can't read what it kept", async () => {
    browser.caches.open = browser.caches.match = () => Promise.reject(new Error("UnknownError"));

    expect(await browser.open("/")).toContain("index-1.js");
    expect(await browser.get("/assets/index-1.js")).toBe("code of /assets/index-1.js");
  });

  it("trusts the page it kept again after a rollback to it", async () => {
    site.deploy("/assets/index-2.js");
    await browser.open("/");
    site.deploy("/assets/index-1.js", "/assets/rounds-1.js");
    await browser.open("/");

    site.asked = [];
    await browser.open("/");
    expect(site.asked).toEqual(["/index.html"]);
  });

  it("removes itself and all it kept when switched off", async () => {
    await browser.run(source("appShellOff.js"));

    expect(await browser.caches.keys()).toEqual([]);
    expect(browser.removed).toBe(true);
    expect(await browser.open("/")).toBeNull();
  });
});
