import { laterCareer, sampleCareer } from "@/testing/fixtures/career";
import { MilestonesCard } from "../components/MilestonesCard";
import { EIGHTEEN_HOLE_TITLES, NO_NEW_RECORDS, newRecordsNote } from "../present";

const lifetime = sampleCareer.windows.lifetime;
const year = sampleCareer.windows.one_year;

export default function MilestonesCardPreview() {
  return (
    <>
      <MilestonesCard title={EIGHTEEN_HOLE_TITLES.milestones.scoring} milestones={lifetime.scoring} onOpenRound={() => {}} />
      <MilestonesCard
        title={EIGHTEEN_HOLE_TITLES.milestones.scoring}
        milestones={year.scoring}
        note={newRecordsNote(year.newRecords ?? 0, sampleCareer.windowDays)}
        onOpenRound={() => {}}
      />
      <MilestonesCard
        title={EIGHTEEN_HOLE_TITLES.milestones.scoring}
        milestones={[]}
        note={newRecordsNote(0, sampleCareer.windowDays)}
        empty={NO_NEW_RECORDS}
        onOpenRound={() => {}}
      />
      <MilestonesCard
        title={EIGHTEEN_HOLE_TITLES.milestones.gir}
        milestones={laterCareer.windows.one_year.gir}
        onOpenRound={() => {}}
      />
    </>
  );
}
