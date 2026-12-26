import { sampleCareer } from "@/testing/fixtures/career";
import { RecordsCard } from "../components/RecordsCard";
import { EIGHTEEN_HOLE_TITLES } from "../present";

export default function RecordsCardPreview() {
  return (
    <>
      <RecordsCard title={EIGHTEEN_HOLE_TITLES.records} records={sampleCareer.windows.lifetime.records} onOpenRound={() => {}} />
      <RecordsCard
        title={EIGHTEEN_HOLE_TITLES.records}
        records={sampleCareer.windows.lifetime.records.map((record) => ({ ...record, value: null, event: null }))}
        onOpenRound={() => {}}
      />
    </>
  );
}
