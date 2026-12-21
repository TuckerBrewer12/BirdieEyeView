"use strict";

const LANE_TYPES = { api: "api", backend: "backend", cleanup: "cleanup", design: "design", "screen-spec": "design", speed: "speed" };
const AREAS = ["frontend", "backend", "api", "user-facing", "ci", "docs"];
const LEVELS = ["risk:low", "risk:glance", "risk:review", "risk:high"];
const MOVED_SHARE = 0.8;
const GLANCE_LINES = 30;

const COLORS = {
  "type:api": "0969da", "type:backend": "8250df", "type:cleanup": "1a7f37", "type:design": "bf3989", "type:speed": "1b7c83", "type:infra": "6e7781",
  frontend: "ddf4ff", backend: "fbefff", api: "ddf4ff", "user-facing": "ffebe9", ci: "eaeef2", docs: "eaeef2",
  "risk:low": "2da44e", "risk:glance": "a2eeef", "risk:review": "d4a72c", "risk:high": "cf222e",
  "warn:migration": "b60205", "warn:scan-output": "b60205", "breaking-api": "b60205",
};
const MANAGED = new Set([...Object.keys(COLORS), "safe-to-merge", "needs-human-review"]);
MANAGED.delete("breaking-api");

const TEST = /(^|\/)(tests?|__tests__)\/|\.(test|spec)\.[jt]sx?$|-snapshots\/|(^|\/)conftest\.py$/;
const DOCS = /^(?!\.(claude|codex|github)\/|docs\/adr\/)(docs\/|.*\.md$)/;
const MIGRATION = /^database\/(migrations\/|schema\.sql$)/;
const SCAN = /^services\/(mistral_|gemini_|scan_)/;
const HIGH = [
  MIGRATION,
  /^(api\/(auth_[^/]*|routers\/auth)\.py|services\/auth_[^/]*\.py)$/,
  /(^|\/)(requirements[^/]*\.txt|package(-lock)?\.json)$/,
  /(^|\/)(\.env\.example|config\.py|railway\.json|nixpacks\.toml|railpack\.toml)$/,
  /^frontend\/(assets|public)\/|^frontend\/(ios|android)\/|(^|\/)[^/]*(logo|favicon|brand-?mark)[^/]*$/i,
];
const LOGIC = /\b(if|else|for|while|switch|case|return|function|await|async|try|catch|throw|new|import|export)\b|=>|\buse[A-Z]\w*\(|\.(map|filter|reduce|find)\(/;
const VISUAL = /className=|style=|\b(px|rem|em)\b|#[0-9a-f]{3,8}\b/i;

const labelNames = (pull) => (pull.labels || []).map((label) => (typeof label === "string" ? label : label.name));
const isTest = (name) => TEST.test(name);

function areasOf(names) {
  const areas = new Set();
  for (const file of names) {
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

function changedLines(files) {
  const added = [];
  const removed = [];
  for (const file of files) {
    for (const line of (file.patch || "").split("\n")) {
      if (line.startsWith("+") && !line.startsWith("+++")) added.push(line.slice(1));
      else if (line.startsWith("-") && !line.startsWith("---")) removed.push(line.slice(1));
    }
  }
  return { added, removed };
}

const normalize = (line) => line.trim().replace(/\b_+(?=\w)/g, "").replace(/\s+/g, " ");
const meaningful = (line) => line.length > 3 && !/^(#|\/\/|from |import |[)\]}]+,?$|pass$|return$|else:$|"""$)/.test(line);

function movedShare(files) {
  if (files.some((file) => file.patch === undefined && file.changes > 0)) return 0;
  const { added, removed } = changedLines(files);
  const pool = new Map();
  for (const line of added.map(normalize).filter(meaningful)) pool.set(line, (pool.get(line) || 0) + 1);
  const gone = removed.map(normalize).filter(meaningful);
  if (!gone.length) return 0;
  let moved = 0;
  for (const line of gone) {
    const left = pool.get(line);
    if (left) { moved += 1; pool.set(line, left - 1); }
  }
  const fresh = [...pool.values()].reduce((sum, count) => sum + count, 0);
  return fresh > Math.max(15, moved * 0.15) ? 0 : moved / gone.length;
}

function isGlance(code) {
  if (!code.every((file) => file.filename.startsWith("frontend/src/") && !file.filename.startsWith("frontend/src/brand/theme/"))) return false;
  if (code.reduce((sum, file) => sum + file.additions + file.deletions, 0) > GLANCE_LINES) return false;
  const { added, removed } = changedLines(code);
  return [...added, ...removed].every((line) => VISUAL.test(line) || !LOGIC.test(line));
}

function riskOf(files) {
  const code = files.filter((file) => !isTest(file.filename) && !DOCS.test(file.filename));
  const names = files.map((file) => file.filename);
  const scanChanged = code.some((file) => SCAN.test(file.filename)) && movedShare(code) < MOVED_SHARE;
  if (scanChanged || names.some((name) => !isTest(name) && HIGH.some((pattern) => pattern.test(name)))) return "risk:high";
  if (!code.length) return "risk:low";
  const areas = areasOf(code.map((file) => file.filename));
  if (!areas.includes("api") && !areas.includes("user-facing") && movedShare(code) >= MOVED_SHARE) return "risk:low";
  if (isGlance(code)) return "risk:glance";
  return "risk:review";
}

function removesApiFields(files) {
  const spec = files.find((file) => file.filename.endsWith("openapi.json"));
  if (!spec || spec.patch === undefined) return false;
  const keys = (lines) => lines.map((line) => line.match(/^\s*"([^"]+)":/)).filter(Boolean).map((match) => match[1]);
  const { added, removed } = changedLines([spec]);
  const kept = new Set(keys(added));
  return keys(removed).some((key) => !kept.has(key));
}

function warningsOf(files) {
  const code = files.filter((file) => !isTest(file.filename));
  return [
    code.some((file) => MIGRATION.test(file.filename)) && "warn:migration",
    code.some((file) => SCAN.test(file.filename)) && movedShare(code.filter((file) => !DOCS.test(file.filename))) < MOVED_SHARE && "warn:scan-output",
    removesApiFields(files) && "breaking-api",
  ].filter(Boolean);
}

function tagsFor({ pull, files }) {
  const areas = areasOf(files.map((file) => file.filename));
  return [`type:${typeOf(labelNames(pull), areas)}`, ...areas, riskOf(files), ...warningsOf(files)];
}

function labelChanges(current, wanted) {
  return {
    add: wanted.filter((name) => !current.includes(name)),
    remove: current.filter((name) => MANAGED.has(name) && !wanted.includes(name)),
  };
}

module.exports = { LEVELS, COLORS, areasOf, typeOf, movedShare, riskOf, warningsOf, tagsFor, labelChanges, labelNames };
