import { queryOptions, useQuery } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { settingsRepository, type SettingsRepository } from "./settingsRepository";

export function settingsQuery(userId: string, repository: SettingsRepository = settingsRepository) {
  return queryOptions({
    queryKey: queryKeys.settings(userId),
    queryFn: () => repository.getSettings(userId),
  });
}

export function useSettings(userId: string, repository: SettingsRepository = settingsRepository) {
  return useQuery(settingsQuery(userId, repository));
}
