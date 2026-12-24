import { TickerNumber } from "@/brand/components/TickerNumber";

export default function TickerNumberPreview() {
  return (
    <div className="flex flex-col items-start gap-4">
      <TickerNumber value={0} className="text-figure" />
      <TickerNumber value={47} className="text-figure" />
      <TickerNumber value={1284} className="text-hero font-semibold" />
    </div>
  );
}
