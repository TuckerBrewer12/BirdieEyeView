import { useEffect, useRef, type Dispatch, type SetStateAction } from "react";
import { useIsMutating } from "@tanstack/react-query";
import { mutationKeys } from "@/data/queryKeys";
import { forgetKeptReview, keepReview, keptReview } from "./keptReview";
import type { ScanReviewDraft } from "./scanModel";
import type { ScanSession } from "./scanSession";

export function useKeepReview(
  userId: string | null,
  review: ScanReviewDraft | null,
  setSession: Dispatch<SetStateAction<ScanSession>>,
): void {
  const openedFor = useRef<string | null>(null);
  const sending =
    useIsMutating({ mutationKey: mutationKeys.saveScan, predicate: (save) => !save.state.isPaused }) > 0;

  useEffect(() => {
    if (!userId) {
      if (openedFor.current) forgetKeptReview();
      openedFor.current = null;
      return;
    }
    if (openedFor.current !== userId) {
      openedFor.current = userId;
      const kept = review ? null : keptReview(userId);
      if (kept) {
        setSession((current) => (current.review ? current : { ...current, review: kept }));
        return;
      }
    }
    if (review && !sending) keepReview(userId, review);
    else forgetKeptReview();
  }, [userId, review, sending, setSession]);
}
