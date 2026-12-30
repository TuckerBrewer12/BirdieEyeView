import { useCallback, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { messageFrom } from "@/lib/userFacingErrors";
import { acceptedFriends, awaitsAnswer, type Friendship } from "@/data/friendsModel";
import { friendsRepository, type FriendsRepository } from "@/data/friendsRepository";
import { useFriendships } from "@/data/useFriendships";
import { useUser } from "@/data/useUser";
import { userRepository, type UserRepository } from "@/data/userRepository";
import { analyticsRepository, type AnalyticsRepository } from "@/pages/analytics/analyticsRepository";
import { benchmarkComparisonQuery } from "@/pages/analytics/useBenchmarkComparison";
import { useSendFriendRequest } from "./useSendFriendRequest";

export type SocialRepository = FriendsRepository & Pick<UserRepository, "getUser">;

const socialRepository: SocialRepository = { ...friendsRepository, getUser: userRepository.getUser };

const MOST_FETCHED_AHEAD = 10;

export interface SocialPageViewModel {
  loading: boolean;
  loadError: string | null;
  showEmpty: boolean;
  friends: Friendship[];
  openRequests: number;
  fetchAhead: (friendId: string) => void;

  myCode: string | null;

  friendCode: string;
  setFriendCode: (code: string) => void;
  sending: boolean;
  codeMissing: boolean;
  sendError: string | null;
  sent: boolean;
  sendRequest: () => void;
}

export function useSocialPageViewModel(
  userId: string,
  repository: SocialRepository = socialRepository,
  comparisons: Pick<AnalyticsRepository, "getBenchmarkComparison"> = analyticsRepository,
): SocialPageViewModel {
  const { data = [], isLoading: loading, isError, error } = useFriendships(userId, repository);
  const { data: user } = useUser(userId, repository);
  const myCode = user?.friend_code || null;
  const {
    mutate: send,
    isPending: sending,
    error: sendFailure,
    reset: resetSend,
  } = useSendFriendRequest(userId, repository);

  const [friendCode, setCode] = useState("");
  const [codeMissing, setCodeMissing] = useState(false);
  const [sent, setSent] = useState(false);

  const friends = useMemo(() => acceptedFriends(data), [data]);
  const loadError = isError ? messageFrom(error, "Could not load your friends.") : null;

  const queryClient = useQueryClient();
  const fetchedAhead = useRef(new Set<string>());
  const fetchAhead = useCallback(
    (friendId: string) => {
      if (fetchedAhead.current.size >= MOST_FETCHED_AHEAD) return;
      fetchedAhead.current.add(friendId);
      const comparison = benchmarkComparisonQuery(userId, { against: "friend", friendId }, comparisons);
      void queryClient.prefetchQuery({ ...comparison, staleTime: "static" });
    },
    [queryClient, userId, comparisons],
  );

  const setFriendCode = useCallback(
    (code: string) => {
      setCode(code.toUpperCase());
      setCodeMissing(false);
      setSent(false);
      resetSend();
    },
    [resetSend],
  );

  const sendRequest = useCallback(() => {
    const code = friendCode.trim();
    setSent(false);
    if (!code) {
      setCodeMissing(true);
      return;
    }
    send(code, {
      onSuccess: () => {
        setCode("");
        setSent(true);
      },
    });
  }, [friendCode, send]);

  return {
    loading,
    loadError,
    showEmpty: !loading && loadError == null && friends.length === 0,
    friends,
    openRequests: data.filter(awaitsAnswer).length,
    fetchAhead,
    myCode,
    friendCode,
    setFriendCode,
    sending,
    codeMissing,
    sendError: sendFailure ? messageFrom(sendFailure, "Could not send that request.") : null,
    sent,
    sendRequest,
  };
}
