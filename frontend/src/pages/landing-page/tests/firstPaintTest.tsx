import { afterEach, describe, expect, it } from "vitest";
import { withLandingFirst } from "../firstPaint";
import { stylesFor } from "../firstPaintStyles";

const FONTS = '<link href="https://fonts.example/css2?family=A&display=swap" rel="stylesheet">';
const APP_STYLES = '<link rel="stylesheet" crossorigin href="/assets/index-1.css">';
const PAGE = `<html><head><script type="module" src="/assets/index-1.js"></script>${FONTS}${APP_STYLES}</head><body><div id="root"></div></body></html>`;

describe("withLandingFirst", () => {
  const html = withLandingFirst(PAGE, ".flex{display:flex}.never-used{color:red}");
  const built = new DOMParser().parseFromString(html, "text/html");

  function openAt(path: string) {
    window.history.replaceState(null, "", path);
    document.body.innerHTML = built.body.innerHTML;
    new Function(built.querySelector("body > script")!.textContent)();
    return document.getElementById("root")!.querySelector("h1");
  }

  afterEach(() => {
    document.body.innerHTML = "";
    window.history.replaceState(null, "", "/");
  });

  it("puts the landing page's own styles in the page, and the full stylesheets after the landing page", () => {
    expect(built.head.querySelector("style")!.textContent).toBe(".flex{display:flex}");
    expect(built.head.querySelectorAll("link[rel=stylesheet]")).toHaveLength(0);
    expect([...built.body.children].map((child) => child.id || child.getAttribute("href") || child.localName)).toEqual([
      "root",
      "landing-first-paint",
      "script",
      "https://fonts.example/css2?family=A&display=swap",
      "/assets/index-1.css",
    ]);
  });

  it("shows a new visitor the landing page at rest, with links that work before the app does", () => {
    expect(openAt("/")).toHaveTextContent("Scan your scorecard.");
    expect(document.querySelector("#root [style*='opacity:0']")).toBeNull();
    expect(document.querySelector("#root a[href='/register']")).not.toBeNull();
  });

  it.each(["/login", "/rounds", "/rounds/r-1"])("shows nothing early on %s", (path) => {
    expect(openAt(path)).toBeNull();
  });

  it("refuses a page with nowhere to put it", () => {
    expect(() => withLandingFirst("<html></html>", "")).toThrow("no empty #root");
  });
});

describe("stylesFor", () => {
  const html = '<p class="md:p-2 [&amp;_svg]:size-4 a,b"></p>';

  it.each([
    [".md\\:p-2{padding:2px}", "an escaped name"],
    [".\\[\\&_svg\\]\\:size-4 svg{width:4px}", "an escaped ampersand"],
    [".a\\,b{color:red}", "an escaped comma"],
    [".x,.md\\:p-2{color:red}", "one of a list"],
    [".md\\:p-2:where(.dark,.dark *){color:red}", "its dark form"],
    ["p{margin:0}", "no class at all"],
    ["@layer base,utilities;", "a statement"],
    ["@property --x{syntax:\"*\";inherits:false}", "a property"],
    ["@media (width>1px){.md\\:p-2{padding:1px}}", "a rule in a block"],
  ])("keeps %s", (css) => {
    expect(stylesFor(html, css)).toBe(css);
  });

  it.each([
    ".x{color:red}",
    ".md\\:p-2 .x{color:red}",
    "@media print{.x{color:red}}",
    "@font-face{font-family:A;src:url(a.woff2)}",
    "@keyframes spin{to{rotate:1turn}}",
    "/* .md\\:p-2{ } ; */",
  ])("drops %s", (css) => {
    expect(stylesFor(html, css)).toBe("");
  });

  it("refuses a stylesheet it can't read", () => {
    expect(() => stylesFor(html, ".x{color:red")).toThrow("never closes");
  });
});
