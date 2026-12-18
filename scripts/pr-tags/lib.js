"use strict";

const LANE_TYPES = { api: "api", backend: "backend", cleanup: "cleanup", design: "design", "screen-spec": "design", speed: "speed" };
const TYPES = ["api", "backend", "cleanup", "design", "speed", "infra"];
const AREAS = ["frontend", "backend", "api", "user-facing", "ci", "docs"];
const SAFE = "safe-to-merge";
const REVIEW = "needs-human-review";
const MAX_LINES = 200;
const PASSING = new Set(["success", "neutral"]);
const RISKY = [/^database\/migrations\//, /^docs\/adr\//, /(^|\/)requirements[^/]*\.txt$/, /(^|\/)package\.json$/];

const COLORS = {
  "type:api": "0969da", "type:backend": "8250df", "type:cleanup": "1a7f37", "type:design": "bf3989", "type:speed": "1b7c83", "type:infra": "6e7781",
  [SAFE]: "2da44e", [REVIEW]: "cf222e",
  frontend: "ddf4ff", backend: "fbefff", api: "ddf4ff", "user-facing": "ffebe9", ci: "eaeef2", docs: "eaeef2",
};
const MANAGED = new Set(Object.keys(COLORS));

const labelNames = (pull) => (pull.labels || []).map((label) => (typeof label === "string" ? label : label.name));

function areasOf(files) {
  const areas = new Set();
  for (const file of files) {
    if (file.startsWith("frontend/")) areas.add("frontend");
    if (/^(api|services|models|analytics|database)\//.test(file)) areas.add("backend");
    if (file.startsWith("api/") || file.endsWith("openapi.json")) areas.add("api");
    if (file.startsWith("frontend/src/pages/") || file.startsWith("frontend/src/brand/")) areas.add("user-facing");
    if (file.startsWith(".github/")) areas.add("ci");
    if (file.startsWith("docs/") || file.endsWith(".md")) areas.add("docs");
  }
  return AREAS.filter((area) => areas.has(area));
}

function typeOf(labels, areas) {
  const lane = labels.find((name) => name.startsWith("lane:"));
  if (lane && LANE_TYPES[lane.slice(5)]) return LANE_TYPES[lane.slice(5)];
  if (areas.includes("backend")) return "backend";
  if (areas.includes("frontend")) return "design";
  return "infra";
}

function latestRuns(runs) {
  const latest = new Map();
  for (const run of [...runs].sort((a, b) => a.id - b.id)) {
    const kept = latest.get(run.name);
    if (!kept || kept.conclusion === "skipped" || run.conclusion !== "skipped") latest.set(run.name, run);
  }
  return [...latest.values()];
}

function checksPass(runs) {
  const counted = latestRuns(runs).filter((run) => run.conclusion !== "skipped");
  return counted.length > 0 && counted.every((run) => run.status === "completed" && PASSING.has(run.conclusion));
}

function isSafe({ pull, detail, files, runs, areas }) {
  return !pull.draft
    && pull.base.ref === "main"
    && detail.mergeable === true
    && detail.mergeable_state !== "dirty"
    && detail.additions + detail.deletions < MAX_LINES
    && !areas.includes("user-facing")
    && !areas.includes("api")
    && !files.some((file) => RISKY.some((pattern) => pattern.test(file)))
    && checksPass(runs);
}

function tagsFor({ pull, detail, files, runs }) {
  const areas = areasOf(files);
  const type = typeOf(labelNames(pull), areas);
  return [`type:${type}`, ...areas, isSafe({ pull, detail, files, runs, areas }) ? SAFE : REVIEW];
}

function labelChanges(current, wanted) {
  return {
    add: wanted.filter((name) => !current.includes(name)),
    remove: current.filter((name) => MANAGED.has(name) && !wanted.includes(name)),
  };
}

module.exports = { TYPES, AREAS, SAFE, REVIEW, COLORS, areasOf, typeOf, latestRuns, checksPass, tagsFor, labelChanges, labelNames };
