import { laterCareer, sampleCareer } from "@/testing/fixtures/career";
import { MilestonesCard } from "../components/MilestonesCard";
import { MILESTONES_TITLE, NO_NEW_RECORDS, newRecordsNote } from "../present";

const lifetime = sampleCareer.windows.lifetime;
const year = sampleCareer.windows.one_year;

export default function MilestonesCardPreview() {
  return (
    <>
      <MilestonesCard
        title={MILESTONES_TITLE}
        milestones={lifetime.scoring}
        next={lifetime.next.scoring}
        onOpenRound={() => {}}
      />
      <MilestonesCard
        title={MILESTONES_TITLE}
        milestones={year.scoring}
        note={newRecordsNote(year.newRecords ?? 0, sampleCareer.windowDays)}
        onOpenRound={() => {}}
      />
      <MilestonesCard
        title={MILESTONES_TITLE}
        milestones={[]}
        note={newRecordsNote(0, sampleCareer.windowDays)}
        empty={NO_NEW_RECORDS}
        onOpenRound={() => {}}
      />
      <MilestonesCard
        title={MILESTONES_TITLE}
        milestones={laterCareer.windows.one_year.gir}
        next={laterCareer.windows.one_year.next.gir}
        onOpenRound={() => {}}
      />
    </>
  );
}
