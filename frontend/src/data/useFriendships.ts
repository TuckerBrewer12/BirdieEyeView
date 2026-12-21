import { queryOptions, useQuery } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";
import { friendsRepository, type FriendsRepository } from "./friendsRepository";

export function friendshipsQuery(
  userId: string,
  repository: Pick<FriendsRepository, "getFriendships"> = friendsRepository,
) {
  return queryOptions({
    queryKey: queryKeys.friendships(userId),
    queryFn: () => repository.getFriendships(userId),
  });
}

export function useFriendships(
  userId: string,
  repository: Pick<FriendsRepository, "getFriendships"> = friendsRepository,
) {
  return useQuery(friendshipsQuery(userId, repository));
}
