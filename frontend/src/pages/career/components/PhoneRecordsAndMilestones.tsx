import { ToggleGroup, ToggleGroupItem } from "@/brand";
import { MILESTONE_GROUPS, type MilestoneGroup, type RecordsAndMilestones } from "../model";
import { MILESTONE_GROUP_LABEL, NO_NEW_RECORDS, newRecordsNote, type SectionTitles } from "../present";
import { MilestonesCard } from "./MilestonesCard";
import { RecordsCard } from "./RecordsCard";

interface PhoneRecordsAndMilestonesProps {
  figures: RecordsAndMilestones;
  titles: SectionTitles;
  windowDays: number;
  group: MilestoneGroup;
  onGroupChange: (group: MilestoneGroup) => void;
  onOpenRound: (roundId: string) => void;
}

export function PhoneRecordsAndMilestones({
  figures,
  titles,
  windowDays,
  group,
  onGroupChange,
  onOpenRound,
}: PhoneRecordsAndMilestonesProps) {
  const scoring = group === "scoring";

  return (
    <>
      <RecordsCard title={titles.records} records={figures.records} onOpenRound={onOpenRound} />
      <MilestonesCard
        title={titles.phoneMilestones}
        milestones={figures[group]}
        note={scoring && figures.newRecords != null ? newRecordsNote(figures.newRecords, windowDays) : null}
        empty={scoring ? NO_NEW_RECORDS : undefined}
        onOpenRound={onOpenRound}
        controls={
          <ToggleGroup
            data-slot="milestone-tabs"
            aria-label={titles.phoneMilestones}
            size="sm"
            value={[group]}
            onValueChange={(values) => {
              const next = MILESTONE_GROUPS.find((option) => option === values[0]);
              if (next) onGroupChange(next);
            }}
          >
            {MILESTONE_GROUPS.map((option) => (
              <ToggleGroupItem key={option} value={option}>
                {MILESTONE_GROUP_LABEL[option]}
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
        }
      />
    </>
  );
}
