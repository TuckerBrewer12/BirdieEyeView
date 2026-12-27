import { laterCareer, sampleCareer } from "@/testing/fixtures/career";
import { MilestonesCard } from "../components/MilestonesCard";
import { NINE_HOLE_TITLES, NO_NEW_RECORDS, newRecordsNote } from "../present";

const lifetime = sampleCareer.windows.lifetime.nineHoles;
const later = laterCareer.windows.one_year.nineHoles;

export default function NineHoleMilestonesCardPreview() {
  return (
    <>
      <MilestonesCard title={NINE_HOLE_TITLES.milestones.scoring} milestones={lifetime.scoring} onOpenRound={() => {}} />
      <MilestonesCard
        title={NINE_HOLE_TITLES.milestones.scoring}
        milestones={later.scoring}
        note={newRecordsNote(later.newRecords ?? 0, laterCareer.windowDays)}
        empty={NO_NEW_RECORDS}
        onOpenRound={() => {}}
      />
      <MilestonesCard title={NINE_HOLE_TITLES.milestones.putting} milestones={lifetime.putting} onOpenRound={() => {}} />
      <MilestonesCard title={NINE_HOLE_TITLES.milestones.gir} milestones={lifetime.gir} onOpenRound={() => {}} />
    </>
  );
}
