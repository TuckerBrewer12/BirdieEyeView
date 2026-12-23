import { StatusTag } from "@/brand/components/StatusTag";

export default function StatusTagPreview() {
  return (
    <div className="flex items-center gap-3">
      <StatusTag>Next</StatusTag>
      <StatusTag>New</StatusTag>
    </div>
  );
}
