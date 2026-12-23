import { Check } from "lucide-react";
import { StatusTag } from "@/brand/components/StatusTag";

export default function StatusTagPreview() {
  return (
    <div className="flex items-center gap-4">
      <span className="flex items-center gap-2.5 text-body-lg font-semibold">
        Goal
        <StatusTag icon={Check}>Reached</StatusTag>
      </span>
      <StatusTag>Reached</StatusTag>
    </div>
  );
}
