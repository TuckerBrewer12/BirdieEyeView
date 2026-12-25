import { StrictMode, Suspense } from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { lazyWithPreload } from "./lazyWithPreload";

function Greeting({ name }: { name: string }) {
  return <p>Hello {name}</p>;
}

describe("lazyWithPreload", () => {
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
});
