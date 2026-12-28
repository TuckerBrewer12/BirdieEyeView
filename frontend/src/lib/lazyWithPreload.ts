import { lazy, useEffect, type ComponentType, type LazyExoticComponent } from "react";
import { reloadOnceForNewDeploy } from "./reloadOnceForNewDeploy";

export type PreloadableComponent<P> = LazyExoticComponent<ComponentType<P>> & { preload: () => Promise<unknown> };

export function resolvedSynchronously<C>(component: C): Promise<{ default: C }> {
  const thenable = { then: (resolve: (module: { default: C }) => void) => resolve({ default: component }) };
  return thenable as unknown as Promise<{ default: C }>;
}

export function lazyWithPreload<P extends object>(load: () => Promise<ComponentType<P>>): PreloadableComponent<P> {
  let loading: Promise<{ default: ComponentType<P> }> | undefined;
  let loaded: ComponentType<P> | undefined;
  const preload = () => {
    loading ??= load().then(
      (component) => {
        loaded = component;
        return { default: component };
      },
      (error: unknown) => {
        loading = undefined;
        throw error;
      },
    );
    return loading;
  };
  return Object.assign(
    lazy(() => (loaded ? resolvedSynchronously(loaded) : preload().catch(reloadOnceForNewDeploy))),
    { preload },
  );
}

function imagesSettled(): Promise<unknown> {
  const pending = [...document.images].filter((image) => !image.complete);
  return Promise.all(
    pending.map(
      (image) =>
        new Promise((resolve) => {
          image.addEventListener("load", resolve, { once: true });
          image.addEventListener("error", resolve, { once: true });
        }),
    ),
  );
}

function pageLoaded(): Promise<unknown> {
  if (document.readyState === "complete") return Promise.resolve();
  return new Promise((resolve) => window.addEventListener("load", resolve, { once: true }));
}

function whenIdle(run: () => void): () => void {
  if (typeof window.requestIdleCallback !== "function") {
    const id = window.setTimeout(run, 0);
    return () => window.clearTimeout(id);
  }
  const id = window.requestIdleCallback(run, { timeout: 2000 });
  return () => window.cancelIdleCallback(id);
}

function afterPageLoad(run: () => void): () => void {
  let cancelled = false;
  let cancelIdle = () => {};
  void pageLoaded()
    .then(imagesSettled)
    .then(() => {
      if (!cancelled) cancelIdle = whenIdle(run);
    });
  return () => {
    cancelled = true;
    cancelIdle();
  };
}

export function usePreloadAfterPageLoad(components: ReadonlyArray<{ preload: () => Promise<unknown> }>): void {
  useEffect(
    () =>
      afterPageLoad(() => {
        for (const component of components) void component.preload().catch(() => undefined);
      }),
    [components],
  );
}
