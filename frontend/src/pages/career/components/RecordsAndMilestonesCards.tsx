import type { RecordsAndMilestones } from "../model";
import { NO_NEW_RECORDS, newRecordsNote, type SectionTitles } from "../present";
import { MilestonesCard } from "./MilestonesCard";
import { RecordsCard } from "./RecordsCard";

interface RecordsAndMilestonesCardsProps {
  figures: RecordsAndMilestones;
  titles: SectionTitles;
  windowDays: number;
  onOpenRound: (roundId: string) => void;
}

export function RecordsAndMilestonesCards({ figures, titles, windowDays, onOpenRound }: RecordsAndMilestonesCardsProps) {
  return (
    <>
      <RecordsCard title={titles.records} records={figures.records} onOpenRound={onOpenRound} />
      <MilestonesCard
        title={titles.milestones.scoring}
        milestones={figures.scoring}
        note={figures.newRecords != null ? newRecordsNote(figures.newRecords, windowDays) : null}
        empty={NO_NEW_RECORDS}
        onOpenRound={onOpenRound}
      />
      <MilestonesCard title={titles.milestones.putting} milestones={figures.putting} onOpenRound={onOpenRound} />
      <MilestonesCard title={titles.milestones.gir} milestones={figures.gir} onOpenRound={onOpenRound} />
    </>
  );
}
