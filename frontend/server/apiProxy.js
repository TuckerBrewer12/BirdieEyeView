import http from "node:http";
import https from "node:https";

const API_CLOSES_IDLE_CONNECTIONS_AFTER_MS = 5_000;
const HOP_BY_HOP = ["connection", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding", "upgrade"];

function endToEnd(headers) {
  const kept = { ...headers };
  for (const name of HOP_BY_HOP) delete kept[name];
  return kept;
}

function requestHeaders(req, target) {
  const headers = {
    ...endToEnd(req.headers),
    host: target.host,
    "x-forwarded-for": req.headers["x-forwarded-for"] ?? req.socket.remoteAddress,
  };
  if (req.headers["transfer-encoding"]) headers["transfer-encoding"] = "chunked";
  return headers;
}

function refuse(res) {
  if (res.headersSent) {
    res.destroy();
    return;
  }
  res.writeHead(502, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
  res.end(JSON.stringify({ detail: "The server is not answering. Try again in a moment." }));
}

export function createApiProxy(origin) {
  const target = new URL(origin);
  const transport = target.protocol === "https:" ? https : http;
  const agent = new transport.Agent({ keepAlive: true, timeout: API_CLOSES_IDLE_CONNECTIONS_AFTER_MS - 1_000 });

  return (req, res) => {
    const upstream = transport.request(
      new URL(target.origin),
      { agent, method: req.method, path: req.url, headers: requestHeaders(req, target) },
      (answer) => {
        res.writeHead(answer.statusCode, endToEnd(answer.headers));
        answer.on("error", () => res.destroy());
        answer.pipe(res);
      },
    );
    upstream.on("error", () => refuse(res));
    res.on("close", () => {
      if (!res.writableFinished) upstream.destroy();
    });
    req.pipe(upstream);
  };
}
