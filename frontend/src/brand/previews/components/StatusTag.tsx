import { Check } from "lucide-react";
import { StatusTag } from "@/brand/components/StatusTag";

export default function StatusTagPreview() {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-4">
        <span className="flex items-center gap-2.5 text-body-lg font-semibold">
          Goal
          <StatusTag icon={Check}>Reached</StatusTag>
        </span>
        <StatusTag>Reached</StatusTag>
      </div>
      <div className="flex items-center gap-3">
        <StatusTag tone="outline">Next</StatusTag>
        <StatusTag tone="outline">New</StatusTag>
      </div>
    </div>
  );
}
