import { ToggleGroup, ToggleGroupItem } from "@/brand";
import { MILESTONE_GROUPS, type Career, type CareerWindowFigures } from "../model";
import { MILESTONE_GROUP_LABEL, MILESTONES_TITLE, NO_NEW_RECORDS, newRecordsNote } from "../present";
import type { CareerPageViewModel } from "../useCareerPageViewModel";
import { MilestonesCard } from "./MilestonesCard";

interface CareerMilestonesProps {
  vm: CareerPageViewModel;
  career: Career;
  figures: CareerWindowFigures;
  onOpenRound: (roundId: string) => void;
  className?: string;
}

export function CareerMilestones({ vm, career, figures, onOpenRound, className }: CareerMilestonesProps) {
  const group = vm.milestoneGroup;
  const scoring = group === "scoring";
  return (
    <MilestonesCard
      className={className}
      title={MILESTONES_TITLE}
      milestones={figures[group]}
      next={figures.next[group]}
      note={scoring && figures.newRecords != null ? newRecordsNote(figures.newRecords, career.windowDays) : null}
      empty={scoring ? NO_NEW_RECORDS : undefined}
      onOpenRound={onOpenRound}
      controls={
        <ToggleGroup
          data-slot="milestone-tabs"
          aria-label={MILESTONES_TITLE}
          value={[group]}
          onValueChange={(values) => {
            const next = MILESTONE_GROUPS.find((option) => option === values[0]);
            if (next) vm.setMilestoneGroup(next);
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
  );
}
