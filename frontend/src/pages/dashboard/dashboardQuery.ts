import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { dashboardRepository, type DashboardRepository } from "./dashboardRepository";

export function dashboardQuery(userId: string, repository: Pick<DashboardRepository, "getDashboard"> = dashboardRepository) {
  return queryOptions({
    queryKey: queryKeys.dashboard(userId),
    queryFn: () => repository.getDashboard(userId),
  });
}
