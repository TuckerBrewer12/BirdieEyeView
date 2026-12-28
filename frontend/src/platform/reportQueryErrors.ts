import type { QueryClient } from "@tanstack/react-query";
import { whenMonitoring } from "./monitoringLoader";

const CODE_BUGS = [TypeError, RangeError, ReferenceError];

export function reportQueryErrors(client: QueryClient): void {
  const reported = new WeakMap<object, Set<string>>();

  function reportCodeBug(owner: object, error: unknown): void {
    if (!(error instanceof Error) || !CODE_BUGS.some((kind) => error instanceof kind)) return;
    const seen = reported.get(owner) ?? new Set<string>();
    if (seen.has(String(error))) return;
    reported.set(owner, seen.add(String(error)));
    whenMonitoring(({ captureException }) => captureException(error));
  }

  client.getQueryCache().subscribe((event) => {
    if (event.type === "updated" && event.action.type === "error") reportCodeBug(event.query, event.action.error);
    if (event.type === "observerAdded") reportCodeBug(event.query, event.observer.getCurrentResult().error);
    if (event.type === "observerResultsUpdated") {
      event.query.observers.forEach((observer) => reportCodeBug(event.query, observer.getCurrentResult().error));
    }
  });
  client.getMutationCache().subscribe((event) => {
    if (event.type === "updated" && event.action.type === "error") reportCodeBug(event.mutation, event.action.error);
  });
}
