import { useSyncExternalStore } from "react";
import { useQueryClient, type Query } from "@tanstack/react-query";

const REFRESH_TAKES_MS = 8000;
const FRESH_MS = 30_000;

function everySecond(onTick: () => void): () => void {
  const timer = setInterval(onTick, 1000);
  return () => clearInterval(timer);
}

function isUnrefreshed(query: Query): boolean {
  const { data, dataUpdatedAt } = query.state;
  return query.isActive() && data !== undefined && dataUpdatedAt < performance.timeOrigin - FRESH_MS;
}

export function useShowsLastVisit(): boolean {
  const queries = useQueryClient().getQueryCache();
  return useSyncExternalStore(everySecond, () => performance.now() > REFRESH_TAKES_MS && queries.getAll().some(isUnrefreshed));
}
