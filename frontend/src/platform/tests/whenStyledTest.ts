import { afterEach, describe, expect, it } from "vitest";
import { whenStyled } from "../whenStyled";

function addStylesheet(href: string, sheet: object | null): HTMLLinkElement {
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.setAttribute("href", href);
  Object.defineProperty(link, "sheet", { value: sheet });
  document.body.append(link);
  return link;
}

describe("whenStyled", () => {
  let renders = 0;
  const render = () => {
    renders += 1;
  };

  afterEach(() => {
    renders = 0;
    document.body.innerHTML = "";
  });

  it("renders at once when the app's styles are in, without waiting for the fonts", () => {
    addStylesheet("/assets/index.css", {});
    addStylesheet("https://fonts.example/css2", null);

    whenStyled(render);

    expect(renders).toBe(1);
  });

  it.each(["load", "error"])("waits for styles still on their way, until they %s", async (event) => {
    const link = addStylesheet("/assets/index.css", null);

    whenStyled(render);
    await Promise.resolve();
    expect(renders).toBe(0);

    link.dispatchEvent(new Event(event));
    await new Promise((resolve) => setTimeout(resolve));
    expect(renders).toBe(1);
  });
});
