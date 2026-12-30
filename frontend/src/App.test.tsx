import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import type { LastVisit } from "./data/lastVisit";
import { ThemeProvider } from "./context/ThemeProvider";
import { FakeColorScheme } from "./testing/fakes/FakeColorScheme";
import { SCANNED_COURSE_NAME, scannedCard } from "./testing/fixtures/scan";

const noLastVisit: LastVisit = { session: null, sessionIs: () => undefined, pageCrashed: () => undefined };
const TOKEN_KEY = "bev_access_token";
const MAY_HAVE_SESSION_KEY = "bev_may_have_session";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

class HeldBackend {
  answerSessionCheck: (reply: Response) => void = () => undefined;
  finishScan: () => void = () => undefined;
  scans = 0;
  private readonly sessionCheck = new Promise<Response>((resolve) => {
    this.answerSessionCheck = resolve;
  });
  private readonly scan = new Promise<Response>((resolve) => {
    this.finishScan = () => resolve(json(200, scannedCard));
  });

  fetch: typeof fetch = async (input) => {
    const url = String(input);
    if (url.endsWith("/api/auth/me")) return this.sessionCheck;
    if (url.endsWith("/api/scan/extract")) {
      this.scans += 1;
      return this.scan;
    }
    return json(200, { ocr_text: "" });
  };
}

function open(path: string) {
  window.history.replaceState(null, "", path);
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ThemeProvider>
        <App lastVisit={noLastVisit} />
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

const headline = () => screen.queryByRole("heading", { level: 1 });
const loading = () => screen.queryByText("Loading…");

describe("while the session check is running", () => {
  let backend: HeldBackend;
  let scheme: FakeColorScheme;

  beforeEach(() => {
    backend = new HeldBackend();
    scheme = new FakeColorScheme({ dark: false }).install();
    vi.stubGlobal("fetch", backend.fetch);
    vi.stubGlobal("scrollTo", () => undefined);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
    scheme.restore();
    window.history.replaceState(null, "", "/");
  });

  it("shows the landing page at once to a browser with no sign of a session", () => {
    open("/");

    expect(headline()).toBeInTheDocument();
    expect(loading()).not.toBeInTheDocument();
  });

  it.each([
    ["was signed in last time", MAY_HAVE_SESSION_KEY, "1"],
    ["holds a token", TOKEN_KEY, "tok-1"],
  ])("waits on / when the browser %s, then shows the landing page on a 401", async (_name, key, value) => {
    localStorage.setItem(key, value);
    open("/");

    expect(loading()).toBeInTheDocument();
    expect(headline()).not.toBeInTheDocument();

    backend.answerSessionCheck(json(401, { detail: "Not authenticated" }));
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  });

  it.each(["/verify-email", "/rounds", "/scan"])("waits on %s", (path) => {
    open(path);

    expect(loading()).toBeInTheDocument();
    expect(window.location.pathname).toBe(path);
  });

  it.each([
    ["/login", "Sign in"],
    ["/register", "Create account"],
    ["/forgot-password", "Reset password"],
    ["/reset-password", "New password"],
  ])("shows %s at once to a browser with no sign of a session", async (path, title) => {
    open(path);

    expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
  });

  it("waits on /login when the browser holds a token", () => {
    localStorage.setItem(TOKEN_KEY, "tok-1");
    open("/login");

    expect(loading()).toBeInTheDocument();
  });

  it("keeps what is typed on /login when the check comes back signed out", async () => {
    open("/login");
    fireEvent.change(await screen.findByLabelText("Email"), { target: { value: "sam@example.com" } });

    await act(async () => backend.answerSessionCheck(json(401, { detail: "Not authenticated" })));

    expect(screen.getByLabelText("Email")).toHaveValue("sam@example.com");
  });

  it("keeps a landing scan going when the check comes back signed out", async () => {
    const { container } = open("/");
    const photo = new File(["card"], "card.jpg", { type: "image/jpeg" });
    fireEvent.change(container.querySelector('input[type="file"]')!, { target: { files: [photo] } });
    fireEvent.click(await screen.findByRole("button", { name: "Scan my scorecard" }));
    await waitFor(() => expect(backend.scans).toBe(1));

    await act(async () => backend.answerSessionCheck(json(401, { detail: "Not authenticated" })));
    await act(async () => backend.finishScan());

    expect(await screen.findByText(`${SCANNED_COURSE_NAME} ·`, { exact: false })).toBeInTheDocument();
    expect(backend.scans).toBe(1);
  });
});
