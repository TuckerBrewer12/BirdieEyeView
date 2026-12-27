import { Component, StrictMode, Suspense, type ReactNode } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { FakeBrowserTab } from "@/testing/fakes/FakeBrowserTab";
import { lazyWithPreload } from "./lazyWithPreload";

function Greeting({ name }: { name: string }) {
  return <p>Hello {name}</p>;
}

class Catcher extends Component<{ children: ReactNode }, { caught: string | null }> {
  override state = { caught: null as string | null };

  static getDerivedStateFromError(error: Error) {
    return { caught: error.message };
  }

  override render() {
    return this.state.caught ?? this.props.children;
  }
}

function filesGone(): Promise<never> {
  return Promise.reject(new Error("Failed to fetch dynamically imported module"));
}

describe("lazyWithPreload", () => {
  let tab: FakeBrowserTab;
  let logged: typeof console.error;

  beforeEach(() => {
    tab = new FakeBrowserTab().install();
    logged = console.error;
  });

  afterEach(() => {
    console.error = logged;
    tab.restore();
  });

  it("loads once however often it is preloaded or rendered", async () => {
    let loads = 0;
    const LazyGreeting = lazyWithPreload(async () => {
      loads += 1;
      return Greeting;
    });

    await Promise.all([LazyGreeting.preload(), LazyGreeting.preload()]);
    render(
      <Suspense fallback={null}>
        <LazyGreeting name="Scottie" />
      </Suspense>,
    );

    expect(await screen.findByText("Hello Scottie")).toBeInTheDocument();
    expect(loads).toBe(1);
  });

  it.each([
    { mode: "in StrictMode", strict: true },
    { mode: "outside StrictMode", strict: false },
  ])("never renders the fallback once preloaded: $mode", async ({ strict }) => {
    const LazyGreeting = lazyWithPreload(async () => Greeting);
    let fallbackRenders = 0;
    const Fallback = () => {
      fallbackRenders += 1;
      return null;
    };
    await LazyGreeting.preload();

    const page = (
      <Suspense fallback={<Fallback />}>
        <LazyGreeting name="Scottie" />
      </Suspense>
    );
    render(strict ? <StrictMode>{page}</StrictMode> : page);

    expect(screen.getByText("Hello Scottie")).toBeInTheDocument();
    expect(fallbackRenders).toBe(0);
  });

  it("tries again after a failed load", async () => {
    let loads = 0;
    const LazyGreeting = lazyWithPreload(async () => {
      loads += 1;
      if (loads === 1) throw new Error("offline");
      return Greeting;
    });

    await expect(LazyGreeting.preload()).rejects.toThrow("offline");
    await LazyGreeting.preload();

    expect(loads).toBe(2);
  });

  it("reloads the tab once when the file is gone as the page renders, and keeps waiting", async () => {
    const Page = lazyWithPreload<object>(filesGone);

    render(
      <Catcher>
        <Suspense fallback={<p>Loading</p>}>
          <Page />
        </Suspense>
      </Catcher>,
    );

    await waitFor(() => expect(tab.reloads).toBe(1));
    expect(screen.getByText("Loading")).toBeInTheDocument();
  });

  it("never reloads for a failed preload", async () => {
    const Page = lazyWithPreload<object>(filesGone);

    await expect(Page.preload()).rejects.toThrow("Failed to fetch");
    await expect(Page.preload()).rejects.toThrow("Failed to fetch");

    expect(tab.reloads).toBe(0);
  });

  it("hands the error to the nearest boundary instead of reloading a second time within the minute", async () => {
    const First = lazyWithPreload<object>(filesGone);
    const Second = lazyWithPreload<object>(filesGone);
    console.error = () => undefined;
    const { rerender } = render(
      <Suspense fallback={null}>
        <First />
      </Suspense>,
    );
    await waitFor(() => expect(tab.reloads).toBe(1));

    rerender(
      <Catcher>
        <Suspense fallback={null}>
          <Second />
        </Suspense>
      </Catcher>,
    );

    expect(await screen.findByText("Failed to fetch dynamically imported module")).toBeInTheDocument();
    expect(tab.reloads).toBe(1);
  });
});
