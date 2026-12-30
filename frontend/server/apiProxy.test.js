import http from "node:http";
import { afterEach, describe, expect, it } from "vitest";
import { createApiProxy } from "./apiProxy.js";
import { createStaticServer } from "./staticServer.js";

const servers = [];

async function listen(server) {
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  servers.push(server);
  return server.address().port;
}

async function site(answer) {
  const api = await listen(http.createServer(answer));
  const index = { contentType: "text/html", variants: { identity: { body: Buffer.from("page"), etag: '"1"' } } };
  const apiProxy = createApiProxy(`http://127.0.0.1:${api}`);
  const port = await listen(createStaticServer(new Map([["/index.html", index]]), { apiProxy }));
  return { url: `http://127.0.0.1:${port}`, api };
}

function read(stream) {
  return new Promise((resolve) => {
    const chunks = [];
    stream.on("data", (chunk) => chunks.push(chunk));
    stream.on("end", () => resolve(Buffer.concat(chunks)));
  });
}

afterEach(async () => {
  for (const server of servers.splice(0)) {
    server.closeAllConnections();
    await new Promise((resolve) => server.close(resolve));
  }
});

describe("createApiProxy", () => {
  it("passes on the method, address, sign-in and body, and returns the API's answer", async () => {
    let seen;
    const { url, api } = await site(async (req, res) => {
      seen = { method: req.method, url: req.url, headers: req.headers, body: (await read(req)).toString() };
      res.writeHead(201, { "content-type": "application/json", etag: 'W/"abc"', "set-cookie": ["a=1", "b=2"] });
      res.end('{"id":7}');
    });

    const res = await fetch(`${url}/api/rounds?limit=2&q=a%20b`, {
      method: "POST",
      body: "18 holes",
      headers: { authorization: "Bearer t", "x-forwarded-for": "203.0.113.9", "x-forwarded-proto": "https" },
    });

    expect(seen).toMatchObject({ method: "POST", url: "/api/rounds?limit=2&q=a%20b", body: "18 holes" });
    expect(seen.headers).toMatchObject({
      authorization: "Bearer t",
      host: `127.0.0.1:${api}`,
      "x-forwarded-for": "203.0.113.9",
      "x-forwarded-proto": "https",
    });
    expect(res.status).toBe(201);
    expect(res.headers.get("etag")).toBe('W/"abc"');
    expect(res.headers.getSetCookie()).toEqual(["a=1", "b=2"]);
    expect(await res.json()).toEqual({ id: 7 });
  });

  it("names the visitor when nothing in front of the web server has", async () => {
    let visitor;
    const { url } = await site((req, res) => {
      visitor = req.headers["x-forwarded-for"];
      res.end();
    });
    await fetch(`${url}/api/health`);
    expect(visitor).toBe("127.0.0.1");
  });

  it("carries a photo-sized upload whole", async () => {
    const { url } = await site(async (req, res) => res.end(String((await read(req)).length)));
    const res = await fetch(`${url}/api/scan/ocr`, { method: "POST", body: Buffer.alloc(8_000_000, 1) });
    expect(await res.text()).toBe("8000000");
  });

  it("keeps pages on the web server", async () => {
    const { url } = await site((_, res) => res.end("api"));
    expect(await (await fetch(`${url}/rounds`)).text()).toBe("page");
  });

  it("answers 502 with a message when the API is down", async () => {
    const { url } = await site(() => undefined);
    const api = servers[0];
    await new Promise((resolve) => api.close(resolve));

    const res = await fetch(`${url}/api/rounds`);
    expect(res.status).toBe(502);
    expect(await res.json()).toEqual({ detail: "The server is not answering. Try again in a moment." });
  });

  it("cuts the answer off when the API dies halfway, instead of ending it as if it were whole", async () => {
    const { url } = await site((_, res) => {
      res.writeHead(200, { "content-length": "100" });
      res.write("half");
      setTimeout(() => res.destroy(), 20);
    });
    await expect(fetch(`${url}/api/rounds`).then((res) => res.text())).rejects.toThrow();
  });

  it("stops the API request when the visitor leaves", async () => {
    let left;
    const stopped = new Promise((resolve) => (left = resolve));
    const visit = new AbortController();
    const { url } = await site((_, res) => {
      res.on("close", left);
      visit.abort();
    });
    await expect(fetch(`${url}/api/scan/ocr`, { signal: visit.signal })).rejects.toThrow();
    await stopped;
  });
});
