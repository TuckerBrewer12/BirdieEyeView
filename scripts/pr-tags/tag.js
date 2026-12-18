"use strict";

const { COLORS, tagsFor, labelChanges, labelNames } = require("./lib.js");

const { GH_TOKEN, REPO, PR, HEAD_SHA } = process.env;
const API = `https://api.github.com/repos/${REPO}/`;
const headers = { authorization: `Bearer ${GH_TOKEN}`, accept: "application/vnd.github+json", "x-github-api-version": "2022-11-28" };

async function call(path, method = "GET", body) {
  const response = await fetch(API + path, { method, headers, body: body && JSON.stringify(body) });
  if (method === "POST" && path === "labels" && response.status === 422) return null;
  if (method === "DELETE" && response.status === 404) return null;
  if (!response.ok) throw new Error(`${method} ${path}: ${response.status} ${await response.text()}`);
  return response.status === 204 ? null : response.json();
}

async function allPages(path) {
  const items = [];
  for (let page = 1; ; page += 1) {
    const batch = await call(`${path}${path.includes("?") ? "&" : "?"}per_page=100&page=${page}`);
    const list = Array.isArray(batch) ? batch : batch.check_runs;
    items.push(...list);
    if (list.length < 100) return items;
  }
}

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function detailOf(number) {
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const detail = await call(`pulls/${number}`);
    if (detail.mergeable !== null) return detail;
    await pause(3000);
  }
  return call(`pulls/${number}`);
}

async function targets() {
  if (PR) return [await call(`pulls/${PR}`)];
  const open = await allPages("pulls?state=open");
  return HEAD_SHA ? open.filter((pull) => pull.head.sha === HEAD_SHA) : open;
}

async function tag(pull, existing) {
  if (pull.state !== "open") return;
  const detail = await detailOf(pull.number);
  const files = (await allPages(`pulls/${pull.number}/files`)).map((file) => file.filename);
  const runs = await allPages(`commits/${detail.head.sha}/check-runs`);
  const current = labelNames(detail);
  const { add, remove } = labelChanges(current, tagsFor({ pull: detail, detail, files, runs }));
  for (const name of add.filter((label) => !existing.has(label))) {
    await call("labels", "POST", { name, color: COLORS[name] });
    existing.add(name);
  }
  if (add.length) await call(`issues/${pull.number}/labels`, "POST", { labels: add });
  for (const name of remove) await call(`issues/${pull.number}/labels/${encodeURIComponent(name)}`, "DELETE");
  console.log(`#${pull.number}: +${add.join(",") || "-"} -${remove.join(",") || "-"}`);
}

async function main() {
  const existing = new Set((await allPages("labels")).map((label) => label.name));
  for (const pull of await targets()) await tag(pull, existing);
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
