import { RoundProgressTag } from "@/brand/components/RoundProgressTag";

export default function RoundProgressTagPreview() {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Half Moon Bay</span>
        <RoundProgressTag round={{ holesPlayed: 14, format: 18 }} />
      </div>
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Half Moon Bay</span>
        <RoundProgressTag round={{ holesPlayed: 9, format: 18 }} />
      </div>
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Twilight Nine</span>
        <RoundProgressTag round={{ holesPlayed: 4, format: 9 }} />
      </div>
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Finished round, no tag</span>
        <RoundProgressTag round={{ holesPlayed: 18, format: 18 }} />
      </div>
    </div>
  );
}
