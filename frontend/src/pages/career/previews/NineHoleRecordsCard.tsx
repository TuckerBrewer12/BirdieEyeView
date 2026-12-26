import { laterCareer, sampleCareer } from "@/testing/fixtures/career";
import { RecordsCard } from "../components/RecordsCard";
import { NINE_HOLE_TITLES } from "../present";

export default function NineHoleRecordsCardPreview() {
  return (
    <>
      <RecordsCard
        title={NINE_HOLE_TITLES.records}
        records={sampleCareer.windows.lifetime.nineHoles.records}
        onOpenRound={() => {}}
      />
      <RecordsCard
        title={NINE_HOLE_TITLES.records}
        records={laterCareer.windows.one_year.nineHoles.records}
        onOpenRound={() => {}}
      />
    </>
  );
}
