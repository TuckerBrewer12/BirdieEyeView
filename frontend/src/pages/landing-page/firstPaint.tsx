import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToString } from "react-dom/server";
import { StaticRouter } from "react-router-dom";
import { ThemeContext, type ThemeValue } from "@/context/theme";
import { SIGNED_IN_KEYS } from "@/lib/sessionToken";
import { stylesFor } from "./firstPaintStyles";
import { LandingPage } from "./LandingPage";

const THEME: ThemeValue = {
  preference: "system",
  resolved: "light",
  setPreference: () => undefined,
  toggle: () => undefined,
};

function showToNewVisitors(signedInKeys: string[]): void {
  try {
    if (location.pathname !== "/" || signedInKeys.some((key) => localStorage.getItem(key))) return;
    const landing = document.getElementById("landing-first-paint") as HTMLTemplateElement;
    document.getElementById("root")!.append(landing.content.cloneNode(true));
  } catch {
    return;
  }
}

const EMPTY_ROOT = '<div id="root"></div>';
const STYLESHEET = /<link\b[^>]*rel="stylesheet"[^>]*>/g;

export function withLandingFirst(html: string, css: string): string {
  if (!html.includes(EMPTY_ROOT)) throw new Error("index.html has no empty #root for the landing page");
  const landing = landingMarkup();
  const stylesheets = (html.match(STYLESHEET) ?? []).map((link) => link.replace("<link", '<link onerror="this.remove()"'));
  const show = `(${showToNewVisitors.toString()})(${JSON.stringify(SIGNED_IN_KEYS)})`;
  return html
    .replace(STYLESHEET, "")
    .replace("</head>", () => `<style>${stylesFor(landing, css)}</style></head>`)
    .replace(EMPTY_ROOT, () =>
      `${EMPTY_ROOT}<template id="landing-first-paint">${landing}</template><script>${show}</script>${stylesheets.join("")}`);
}

function landingMarkup(): string {
  return renderToString(
    <QueryClientProvider client={new QueryClient()}>
      <ThemeContext.Provider value={THEME}>
        <StaticRouter location="/">
          <LandingPage alreadyOnScreen />
        </StaticRouter>
      </ThemeContext.Provider>
    </QueryClientProvider>,
  );
}
