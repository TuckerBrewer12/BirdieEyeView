import source from "./source.js";
import { tester } from "./tester.js";

tester.run("source/no-doc-comment", source.rules["no-doc-comment"], {
  valid: [
    "// jsdom has no matchMedia.\nconst a = 1;",
    "/* eslint-disable-next-line no-console -- reason */\nconst a = 1;",
    "const glob = '/**/*.ts';",
  ],
  invalid: [
    { code: "/** Adds two numbers. */\nfunction add(a, b) { return a + b; }", errors: [{ messageId: "docComment" }] },
    { code: "class A {\n  /**\n   * Opens it.\n   */\n  open() {}\n}", errors: [{ messageId: "docComment" }] },
  ],
});

tester.run("source/dates-from-domain", source.rules["dates-from-domain"], {
  valid: ["const now = new Date();", "const t = Date.now();"],
  invalid: [
    { code: "const d = new Date('2026-05-01');", errors: [{ messageId: "parse" }] },
    { code: "const d = new Date(round.date);", errors: [{ messageId: "parse" }] },
    { code: "const d = new Date(2026, 4, 1);", errors: [{ messageId: "parse" }] },
    { code: "const t = Date.parse(value);", errors: [{ messageId: "parse" }] },
  ],
});
