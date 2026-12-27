import type { ReactNode } from "react";
import { ScorecardCard } from "@/brand/components/ScorecardCard";
import { ScorecardTable, type ScorecardEdits } from "@/brand/components/ScorecardTable";
import type { Round } from "@/domain";
import { courseLabel } from "@/domain/course";

interface RoundScorecardProps {
  round: Round;
  teeBox?: string | null;
  edits?: ScorecardEdits;
  toCheck?: readonly number[];
  action?: ReactNode;
  className?: string;
}

function RoundScorecard({ round, teeBox, edits, toCheck, action, className }: RoundScorecardProps) {
  const courseLine = [courseLabel(round.course?.name), round.course?.location].filter(Boolean).join(" · ");
  const sides = (["front", "back"] as const).filter((side) => round[`${side}Nine`].holes.length > 0);

  return (
    <ScorecardCard data-slot="round-scorecard" bar={courseLine} action={action} sides={sides} className={className}>
      {(nine) => <ScorecardTable round={round} teeBox={teeBox} edits={edits} toCheck={toCheck} nine={nine} />}
    </ScorecardCard>
  );
}

export { RoundScorecard };
