import { useMemo, useRef, useState, type ReactNode } from "react";
import { newScanSession, ScanSessionContext, type ScanSession } from "./scanSession";
import { useResumePendingScan } from "./useResumePendingScan";

const stayPut = () => undefined;

export function ScanSessionProvider({
  children,
  signedIn = false,
  openScan = stayPut,
}: {
  children: ReactNode;
  signedIn?: boolean;
  openScan?: () => void;
}) {
  const [session, setSession] = useState<ScanSession>(() => newScanSession());
  const readingRef = useRef<AbortController | null>(null);
  useResumePendingScan(signedIn, session.review, setSession, openScan);
  const store = useMemo(() => ({ session, setSession, readingRef }), [session]);
  return <ScanSessionContext.Provider value={store}>{children}</ScanSessionContext.Provider>;
}
