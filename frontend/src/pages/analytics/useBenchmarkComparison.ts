import { queryOptions, useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import type { BenchmarkTarget } from "@/domain/benchmark";
import { analyticsRepository, type AnalyticsRepository } from "./analyticsRepository";

type BenchmarkRepository = Pick<AnalyticsRepository, "getBenchmarkComparison">;

export function benchmarkComparisonQuery(
  userId: string,
  target: BenchmarkTarget | null,
  repository: BenchmarkRepository = analyticsRepository,
) {
  return queryOptions({
    queryKey: queryKeys.benchmarkComparison(userId, target),
    queryFn: () => repository.getBenchmarkComparison(userId, target!),
  });
}

export function useBenchmarkComparison(
  userId: string,
  target: BenchmarkTarget | null,
  repository: BenchmarkRepository = analyticsRepository,
) {
  return useQuery({ ...benchmarkComparisonQuery(userId, target, repository), enabled: target != null });
}
