import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { dashboardRepository, type DashboardRepository } from "./dashboardRepository";
import { appCountsFrom, type AppCounts } from "./model";

const REFRESH_MS = 15_000;

export interface AppCountsState {
  counts: AppCounts | null;
  failed: boolean;
  retry: () => void;
}

export function useAppCounts(
  isAppOwner: boolean,
  repository: Pick<DashboardRepository, "getAppCounts"> = dashboardRepository,
): AppCountsState {
  const { data, isError, refetch } = useQuery({
    queryKey: queryKeys.appCounts(),
    queryFn: () => repository.getAppCounts(),
    enabled: isAppOwner,
    refetchInterval: REFRESH_MS,
  });
  const counts = useMemo(() => (isAppOwner && data ? appCountsFrom(data) : null), [isAppOwner, data]);

  return { counts, failed: isAppOwner && isError && !data, retry: () => void refetch() };
}
