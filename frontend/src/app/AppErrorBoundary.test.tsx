import { Suspense, type ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { close } from "@sentry/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeBrowserTab } from "@/testing/fakes/FakeBrowserTab";
import { lazyWithPreload } from "@/lib/lazyWithPreload";
import { loadMonitoring } from "@/platform/monitoringLoader";
import { AppErrorBoundary } from "./AppErrorBoundary";

const MESSAGE = "Failed to fetch dynamically imported module: /assets/login-old.js";

function filesGone(): Promise<never> {
  return Promise.reject(new Error(MESSAGE));
}

function sentEvents(requestBodies: string[]): string[] {
  return requestBodies.filter((body) => body.includes('"type":"event"') && body.includes(MESSAGE));
}

describe("AppErrorBoundary", () => {
  let tab: FakeBrowserTab;
  let requestBodies: string[];
  let logged: typeof console.error;

  beforeEach(() => {
    tab = new FakeBrowserTab().install();
    requestBodies = [];
    vi.stubGlobal("fetch", async (_url: string, init: RequestInit) => {
      requestBodies.push(String(init.body));
      return new Response("{}");
    });
    logged = console.error;
    console.error = () => undefined;
  });

  afterEach(async () => {
    await close();
    console.error = logged;
    tab.restore();
  });

  it("shows a Reload button instead of a blank page when a second load fails inside the minute", async () => {
    const First = lazyWithPreload<object>(filesGone);
    const Second = lazyWithPreload<object>(filesGone);
    const { rerender } = render(
      <AppErrorBoundary>
        <Suspense fallback={null}>
          <First />
        </Suspense>
      </AppErrorBoundary>,
    );
    await waitFor(() => expect(tab.reloads).toBe(1));

    rerender(
      <AppErrorBoundary>
        <Suspense fallback={null}>
          <Second />
        </Suspense>
      </AppErrorBoundary>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "Reload" }));

    expect(screen.getByRole("alert")).toHaveTextContent("Something went wrong");
    expect(tab.reloads).toBe(2);
  });

  it("says the page crashed, and only then", () => {
    let crashes = 0;
    const Broken = (): never => {
      throw new Error("bad figures");
    };
    const page = (child: ReactNode) => <AppErrorBoundary onCrash={() => (crashes += 1)}>{child}</AppErrorBoundary>;
    const { rerender } = render(page("fine"));
    expect(crashes).toBe(0);

    rerender(page(<Broken />));
    expect(crashes).toBe(1);
  });

  it("reports the error to Sentry exactly once", async () => {
    loadMonitoring({ VITE_SENTRY_DSN: "https://key@o1.ingest.sentry.io/2" });
    const First = lazyWithPreload<object>(filesGone);
    const Second = lazyWithPreload<object>(filesGone);
    const { rerender } = render(
      <Suspense fallback={null}>
        <First />
      </Suspense>,
    );
    await waitFor(() => expect(tab.reloads).toBe(1));
    rerender(
      <AppErrorBoundary>
        <Suspense fallback={null}>
          <Second />
        </Suspense>
      </AppErrorBoundary>,
    );
    await screen.findByRole("button", { name: "Reload" });

    await waitFor(() => expect(sentEvents(requestBodies)).toHaveLength(1));
    await new Promise((resolve) => setTimeout(resolve, 200));
    expect(sentEvents(requestBodies)).toHaveLength(1);
  });
});
