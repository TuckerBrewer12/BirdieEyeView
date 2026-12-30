import { useMemo, useRef, useState, type ReactNode } from "react";
import { newScanSession, ScanSessionContext, type ScanSession } from "./scanSession";
import { useKeepReview } from "./useKeepReview";
import { useResumePendingScan } from "./useResumePendingScan";

const stayPut = () => undefined;

export function ScanSessionProvider({
  children,
  userId = null,
  openScan = stayPut,
}: {
  children: ReactNode;
  userId?: string | null;
  openScan?: () => void;
}) {
  const [session, setSession] = useState<ScanSession>(() => newScanSession());
  const readingRef = useRef<AbortController | null>(null);
  useResumePendingScan(userId != null, session.review, setSession, openScan);
  useKeepReview(userId, session.review, setSession);
  const store = useMemo(() => ({ session, setSession, readingRef }), [session]);
  return <ScanSessionContext.Provider value={store}>{children}</ScanSessionContext.Provider>;
}
