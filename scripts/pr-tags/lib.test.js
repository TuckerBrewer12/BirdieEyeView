"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { tagsFor, labelChanges, checksPass, areasOf } = require("./lib.js");

const run = (id, name, conclusion, status = "completed") => ({ id, name, status, conclusion });
const green = [run(1, "Tests", "success"), run(2, "PR size", "success"), run(3, "MVVM Bot", "skipped")];
const pr = (over = {}) => {
  const { files = ["services/round.py"], runs = green, labels = [], draft = false, base = "main", lines = 40, mergeable = true, state = "clean" } = over;
  return { pull: { draft, base: { ref: base }, labels: labels.map((name) => ({ name })) }, detail: { additions: lines, deletions: 0, mergeable, mergeable_state: state }, files, runs };
};

test("takes the type from the lane label, then from the files", () => {
  assert.equal(tagsFor(pr({ labels: ["agent", "lane:screen-spec"] }))[0], "type:design");
  assert.equal(tagsFor(pr({ files: ["services/a.py", "frontend/src/x.ts"] }))[0], "type:backend");
  assert.equal(tagsFor(pr({ files: ["frontend/src/x.ts"] }))[0], "type:design");
  assert.equal(tagsFor(pr({ files: [".github/workflows/x.yml"] }))[0], "type:infra");
});

test("marks a small passing backend change safe to merge", () => {
  assert.deepEqual(tagsFor(pr()), ["type:backend", "backend", "safe-to-merge"]);
});

test("sends anything risky or unfinished to human review", () => {
  const cases = [
    { draft: true }, { base: "other" }, { lines: 200 }, { mergeable: null }, { mergeable: false, state: "dirty" },
    { files: ["frontend/src/pages/home/Home.tsx"] }, { files: ["api/routes/scan.py"] },
    { files: ["database/migrations/042_add.sql"] }, { files: ["docs/adr/0002-x.md"] }, { files: ["frontend/package.json"] },
    { runs: [] }, { runs: [run(1, "Tests", "failure")] }, { runs: [run(1, "Tests", null, "in_progress")] },
  ];
  for (const over of cases) assert.equal(tagsFor(pr(over)).at(-1), "needs-human-review", JSON.stringify(over));
});

test("judges checks by the latest run of each name", () => {
  assert.equal(checksPass([run(1, "Tests", "failure"), run(2, "Tests", "success")]), true);
  assert.equal(checksPass([run(1, "PR size", "success"), run(2, "PR size", "skipped")]), true);
  assert.equal(checksPass([run(1, "Bot", "skipped")]), false);
});

test("only adds or removes the labels it owns", () => {
  const changes = labelChanges(["agent", "lane:api", "type:design", "safe-to-merge", "frontend"], ["type:api", "api", "needs-human-review"]);
  assert.deepEqual(changes, { add: ["type:api", "api", "needs-human-review"], remove: ["type:design", "safe-to-merge", "frontend"] });
});

test("finds each area once, in a fixed order", () => {
  assert.deepEqual(areasOf(["docs/a.md", "api/x.py", ".github/y.yml", "api/z.py"]), ["backend", "api", "ci", "docs"]);
});
