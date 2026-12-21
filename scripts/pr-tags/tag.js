"use strict";

const { COLORS, tagsFor, labelChanges, labelNames } = require("./lib.js");

const { GH_TOKEN, REPO, PR } = process.env;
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
    items.push(...batch);
    if (batch.length < 100) return items;
  }
}

async function tag(pull, existing) {
  if (pull.state !== "open") return;
  const files = await allPages(`pulls/${pull.number}/files`);
  const { add, remove } = labelChanges(labelNames(pull), tagsFor({ pull, files }));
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
  const pulls = PR ? [await call(`pulls/${PR}`)] : await allPages("pulls?state=open");
  for (const pull of pulls) await tag(pull, existing);
}

main().catch((error) => {
  console.error(error.message);
  process.exit(1);
});
