import { useEffect, useRef } from "react";
import { forgetPendingScan, pendingScan } from "@/data/pendingScan";
import { reviewFromScan, todayIso } from "./scanModel";
import { newScanSession, useScanSession } from "./scanSession";

export function useResumePendingScan(openScan: () => void): void {
  const { session, setSession } = useScanSession();
  const resumed = useRef(false);
  const showedReview = useRef(false);

  useEffect(() => {
    const scan = pendingScan();
    if (!scan) return;
    resumed.current = true;
    setSession({ ...newScanSession(), review: reviewFromScan(scan, todayIso()) });
    openScan();
  }, [setSession, openScan]);

  useEffect(() => {
    if (!resumed.current) return;
    if (session.review) {
      showedReview.current = true;
    } else if (showedReview.current) {
      resumed.current = false;
      showedReview.current = false;
      forgetPendingScan();
    }
  }, [session.review]);
}
