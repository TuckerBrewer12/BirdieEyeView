import { RecordBadges } from "@/brand/components/RecordBadges";

export default function RecordBadgesPreview() {
  return (
    <div className="flex flex-col gap-4">
      <RecordBadges
        records={[
          { kind: "lowest-score", value: 69 },
          { kind: "fewest-putts", value: 28 },
        ]}
      />
      <RecordBadges
        records={[
          { kind: "highest-score", value: 85 },
          { kind: "most-putts", value: 36 },
        ]}
      />
      <RecordBadges records={[{ kind: "most-played", value: 2 }]} />
    </div>
  );
}
