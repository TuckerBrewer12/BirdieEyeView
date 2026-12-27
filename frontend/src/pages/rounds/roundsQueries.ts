import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "@/data/queryKeys";
import { roundsRepository, type RoundsRepository } from "./roundsRepository";

export function roundsQuery(userId: string, repository: Pick<RoundsRepository, "getRoundsForUser"> = roundsRepository) {
  return queryOptions({
    queryKey: queryKeys.rounds(userId),
    queryFn: () => repository.getRoundsForUser(userId, 100),
  });
}

export function roundQuery(roundId: string | undefined, repository: Pick<RoundsRepository, "getRound"> = roundsRepository) {
  return queryOptions({
    queryKey: queryKeys.round(roundId),
    queryFn: () => repository.getRound(roundId!),
    enabled: !!roundId,
    staleTime: 5 * 60 * 1000,
  });
}

export function roundComparisonQuery(
  userId: string,
  roundId: string,
  repository: Pick<RoundsRepository, "getRoundComparison"> = roundsRepository,
) {
  return queryOptions({
    queryKey: queryKeys.roundComparison(userId, roundId),
    queryFn: () => repository.getRoundComparison(userId, roundId),
  });
}
