import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { forgetPendingScan, pendingScan } from "@/data/pendingScan";
import { reviewFromScan, todayIso } from "./scanModel";
import { newScanSession, useScanSession } from "./scanSession";

export function ResumePendingScan() {
  const { session, setSession } = useScanSession();
  const navigate = useNavigate();
  const resumed = useRef(false);
  const showedReview = useRef(false);

  useEffect(() => {
    const scan = pendingScan();
    if (!scan) return;
    resumed.current = true;
    setSession({ ...newScanSession(), review: reviewFromScan(scan, todayIso()) });
    void navigate("/scan", { replace: true });
  }, [setSession, navigate]);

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

  return null;
}
