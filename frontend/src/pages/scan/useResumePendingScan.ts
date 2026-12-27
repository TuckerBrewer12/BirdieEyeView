import { useEffect, useRef, type Dispatch, type SetStateAction } from "react";
import { forgetPendingScan, pendingScan } from "@/data/pendingScan";
import { reviewFromScan, todayIso, type ScanReviewDraft } from "./scanModel";
import { newScanSession, type ScanSession } from "./scanSession";

export function useResumePendingScan(
  signedIn: boolean,
  review: ScanReviewDraft | null,
  setSession: Dispatch<SetStateAction<ScanSession>>,
  openScan: () => void,
): void {
  const resumed = useRef(false);
  const showedReview = useRef(false);

  useEffect(() => {
    if (!signedIn) return;
    const pending = pendingScan();
    if (!pending) return;
    resumed.current = true;
    setSession({ ...newScanSession(), review: reviewFromScan(pending.scan, todayIso(), pending.holes, pending.rows) });
    openScan();
  }, [signedIn, setSession, openScan]);

  useEffect(() => {
    if (!resumed.current) return;
    if (review) {
      showedReview.current = true;
    } else if (showedReview.current) {
      resumed.current = false;
      showedReview.current = false;
      forgetPendingScan();
    }
  }, [review]);
}
