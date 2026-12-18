import { benchmarkComparisonFrom } from "@/domain/benchmark";
import type { BenchmarkComparisonDto } from "@/types/api";
import type { AnalyticsRepository } from "../analytics/analyticsRepository";
import { playedCourseFrom } from "../analytics/analyticsRepository";
import type { DashboardRepository } from "../dashboard/dashboardRepository";
import { demoGolfer } from "./demoGolfer";

export const DEMO_GOLFER_ID = demoGolfer.profile.id;

const BENCHMARKS: Record<string, BenchmarkComparisonDto | undefined> = demoGolfer.benchmarks;

export const demoRepository: DashboardRepository & AnalyticsRepository = {
  getDashboard: async () => demoGolfer.dashboard,
  getAnalytics: async () => demoGolfer.analytics,
  getPlayedCourses: async () => demoGolfer.playedCourses.map(playedCourseFrom),
  getUser: async () => demoGolfer.profile,
  updateUser: async () => demoGolfer.profile,
  getGoalReport: async () => demoGolfer.goalReport,
  getFriendships: async () => [],
  getBenchmarkComparison: async (_userId, target) => {
    const found = target.against === "handicap" ? BENCHMARKS[`handicap:${target.handicap}`] : undefined;
    if (!found) throw new Error("The demo golfer has no benchmark for that comparison.");
    return benchmarkComparisonFrom(found);
  },
};
