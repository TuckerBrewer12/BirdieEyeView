import { OfflineBar } from "@/brand/components/OfflineBar";

const MESSAGE = "You’re offline. Saves wait until you’re back online.";

export default function OfflineBarPreview() {
  return (
    <div className="flex flex-col gap-4">
      <OfflineBar>{MESSAGE}</OfflineBar>
      <OfflineBar className="max-w-sm">{MESSAGE}</OfflineBar>
      <OfflineBar className="max-w-xs">{MESSAGE}</OfflineBar>
    </div>
  );
}
