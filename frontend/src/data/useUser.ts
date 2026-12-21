import { queryOptions, useQuery } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";
import { userRepository, type UserRepository } from "./userRepository";

export function userQuery(userId: string, repository: Pick<UserRepository, "getUser"> = userRepository) {
  return queryOptions({
    queryKey: queryKeys.user(userId),
    queryFn: () => repository.getUser(userId),
  });
}

export function useUser(userId: string, repository: Pick<UserRepository, "getUser"> = userRepository) {
  return useQuery(userQuery(userId, repository));
}
