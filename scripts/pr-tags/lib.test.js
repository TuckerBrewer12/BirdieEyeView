"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { tagsFor, riskOf, warningsOf, labelChanges, areasOf } = require("./lib.js");

const file = (filename, added = [], removed = []) => ({
  filename,
  additions: added.length,
  deletions: removed.length,
  changes: added.length + removed.length,
  patch: ["@@ -1 +1 @@", ...removed.map((line) => `-${line}`), ...added.map((line) => `+${line}`)].join("\n"),
});
const body = Array.from({ length: 30 }, (_, i) => `    total_${i} = sum(values[h] for h in holes_${i})`);

test("moving code between files is low risk", () => {
  const files = [file("services/round_math.py", body), file("services/rounds.py", ["from services.round_math import total"], body)];
  assert.equal(riskOf(files), "risk:low");
});

test("a scan change hidden among moved code still counts", () => {
  const files = [file("tests/test_a.py", body), file("tests/test_b.py", [], body), file("services/scan_assembly.py", ["return merge(b, a)"], ["return merge(a, b)"])];
  assert.equal(riskOf(files), "risk:high");
  assert.deepEqual(warningsOf(files), ["warn:scan-output"]);
  const moved = [file("services/scorecard_rows.py", body), file("services/mistral_scorecard_parser.py", [], body)];
  assert.equal(riskOf(moved), "risk:low");
  assert.deepEqual(warningsOf(moved), []);
});

test("tests and docs alone are low risk, design records are not", () => {
  assert.equal(riskOf([file("tests/test_rounds.py", ["assert True"]), file("docs/practices/x.md", ["text"])]), "risk:low");
  assert.equal(riskOf([file("docs/adr/0002-x.md", ["decision"])]), "risk:review");
  assert.equal(riskOf([file(".claude/skills/agent-pr/SKILL.md", ["new rule"])]), "risk:review");
});

test("a small styling change only needs a glance", () => {
  const files = [file("frontend/src/pages/home/Home.tsx", ['<div className="mt-2 gap-3">'], ['<div className="mt-6 gap-4">'])];
  assert.equal(riskOf(files), "risk:glance");
});

test("new logic, theme tokens or a big visual change need a review", () => {
  assert.equal(riskOf([file("frontend/src/pages/home/Home.tsx", ["if (rounds.length) return null;"])]), "risk:review");
  assert.equal(riskOf([file("frontend/src/pages/home/Home.tsx", ['if (loading) return <Spinner className="mt-2" />;'])]), "risk:review");
  assert.equal(riskOf([file("frontend/src/brand/theme/tokens.ts", ["  text: 14,"], ["  text: 16,"])]), "risk:review");
  assert.equal(riskOf([file("services/rounds.py", body)]), "risk:review");
});

test("logo, sign-in, migrations, dependencies, config and scan changes are high risk", () => {
  for (const name of ["frontend/public/favicon.svg", "services/auth_tokens.py", "database/migrations/042_add.sql", "frontend/package.json", ".env.example", "services/mistral_scorecard_parser.py"]) {
    assert.equal(riskOf([file(name, ["x = 1 + compute(y)"])]), "risk:high", name);
  }
});

test("a renamed file keeps the risk of its old path", () => {
  const renamed = { ...file("database/old_schema.sql"), previous_filename: "database/schema.sql" };
  assert.equal(riskOf([renamed]), "risk:high");
  assert.deepEqual(warningsOf([renamed]), ["warn:migration"]);
});

test("warns about migrations and scan output, and leaves breaking-api to the API contract check", () => {
  assert.deepEqual(warningsOf([file("database/schema.sql", ["ALTER TABLE x"])]), ["warn:migration"]);
  assert.deepEqual(warningsOf([file("services/scan_assembly.py", ["return merge(a, b)"])]), ["warn:scan-output"]);
  assert.deepEqual(warningsOf([file("frontend/openapi.json", ['  "par": {'], ['  "course_par": {'])]), []);
});

test("tags a lane PR with its type, areas and level", () => {
  const pull = { labels: [{ name: "agent" }, { name: "lane:screen-spec" }] };
  assert.deepEqual(tagsFor({ pull, files: [file("frontend/src/pages/home/Home.tsx", ['<p className="text-sm">'], ['<p className="text-base">'])] }),
    ["type:design", "frontend", "user-facing", "risk:glance"]);
});

test("only adds or removes the labels it owns", () => {
  const changes = labelChanges(["agent", "lane:api", "risk:low", "safe-to-merge", "breaking-api"], ["type:api", "risk:review"]);
  assert.deepEqual(changes, { add: ["type:api", "risk:review"], remove: ["risk:low", "safe-to-merge"] });
});

test("finds each area once, in a fixed order", () => {
  assert.deepEqual(areasOf(["docs/a.md", "api/x.py", ".github/y.yml", "api/z.py"]), ["backend", "api", "ci", "docs"]);
});
