import { CircleAlert } from "lucide-react";
import { Alert, AlertDescription } from "@/brand/components/Alert";
import { ScanReport } from "@/brand/components/ScanReport";
import type { ScanReportStatus } from "@/domain/scanReport";

const noop = () => undefined;

function UnderFailure({ status }: { status: ScanReportStatus }) {
  return (
    <div className="flex flex-col gap-2">
      <Alert tone="warning" role="alert">
        <CircleAlert />
        <AlertDescription>
          <strong className="font-semibold">Couldn't read this card.</strong> Try a flatter, brighter photo.
        </AlertDescription>
      </Alert>
      <ScanReport status={status} error={null} onSend={noop} />
    </div>
  );
}

export default function ScanReportPreview() {
  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <UnderFailure status="idle" />
      <UnderFailure status="sent" />
    </div>
  );
}
