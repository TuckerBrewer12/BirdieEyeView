import { useState } from "react";
import { Check, Info } from "lucide-react";
import { Alert, AlertDescription, AlertRetry } from "@/brand/components/Alert";
import { ConfirmDialog } from "@/brand/components/ConfirmDialog";
import type { ScanReportStatus } from "@/domain/scanReport";

interface ScanReportProps {
  status: ScanReportStatus;
  error: string | null;
  onSend: () => void;
  className?: string;
}

const DISCLAIMER =
  "We'll get the photo and why it couldn't be read, so we can learn to read cards like it. Nothing about your account goes with it.";

function ScanReport({ status, error, onSend, className }: ScanReportProps) {
  const [open, setOpen] = useState(false);
  const sent = status === "sent";
  const sending = status === "sending";

  return (
    <>
      <Alert tone="info" role="note" data-slot="scan-report" className={className}>
        <Info />
        <AlertDescription>Should this photo have worked?</AlertDescription>
        <AlertRetry
          aria-disabled={sent || undefined}
          onClick={sent ? undefined : () => setOpen(true)}
          className="aria-disabled:cursor-default aria-disabled:hover:border-input"
        >
          {sent && <Check data-icon="inline-start" />}
          {sent ? "Report sent" : "Report scan"}
        </AlertRetry>
      </Alert>
      <ConfirmDialog
        open={open && !sent}
        onOpenChange={setOpen}
        tone="default"
        title="Report this scan?"
        detail={DISCLAIMER}
        confirmLabel={sending ? "Sending report…" : "Send report"}
        pending={sending}
        error={error}
        onConfirm={onSend}
      />
    </>
  );
}

export { ScanReport };
export type { ScanReportProps };
