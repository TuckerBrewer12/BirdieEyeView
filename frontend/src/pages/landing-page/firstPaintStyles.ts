const TOP_LEVEL_COMMA = /(?<!\\),(?![^(]*\))/;
const CLASS_NAME = /\.((?:\\.|[\w-])+)/g;

function ruleEnd(css: string, open: number): number {
  let depth = 0;
  for (let at = open; at < css.length; at++) {
    if (css[at] === "\\") at++;
    else if (css[at] === "{") depth++;
    else if (css[at] === "}" && --depth === 0) return at;
  }
  throw new Error("The stylesheet has a block that never closes");
}

function reaches(selectors: string, used: ReadonlySet<string>): boolean {
  return selectors.split(TOP_LEVEL_COMMA).some((selector) =>
    [...selector.matchAll(CLASS_NAME)].every((match) => used.has(match[1].replace(/\\(.)/g, "$1"))),
  );
}

function keep(css: string, used: ReadonlySet<string>): string {
  let kept = "";
  for (let at = 0; at < css.length; ) {
    const open = css.indexOf("{", at);
    const statement = css.indexOf(";", at);
    if (statement !== -1 && (open === -1 || statement < open)) {
      kept += css.slice(at, statement + 1);
      at = statement + 1;
      continue;
    }
    if (open === -1) break;
    const end = ruleEnd(css, open);
    const head = css.slice(at, open).trim();
    const body = css.slice(open + 1, end);
    if (/^@(media|supports|layer|container)/.test(head)) {
      const inside = keep(body, used);
      if (inside) kept += `${head}{${inside}}`;
    } else if (!/^@(font-face|keyframes)/.test(head) && (head[0] === "@" || reaches(head, used))) {
      kept += `${head}{${body}}`;
    }
    at = end + 1;
  }
  return kept;
}

function classesOf(html: string): string[] {
  return [...html.matchAll(/ class="([^"]*)"/g)].flatMap((match) =>
    match[1].replaceAll("&amp;", "&").replaceAll("&#x27;", "'").replaceAll("&gt;", ">").split(" "),
  );
}

export function stylesFor(html: string, css: string): string {
  return keep(css.replace(/\/\*[\s\S]*?\*\//g, ""), new Set([...classesOf(html), "dark"]));
}
