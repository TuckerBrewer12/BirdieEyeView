import type { ReactNode } from "react";
import { ScorecardCard } from "@/brand/components/ScorecardCard";
import { ScorecardTable, type ScorecardEdits, type ScorecardPick } from "@/brand/components/ScorecardTable";
import type { Round } from "@/domain";
import { courseLabel } from "@/domain/course";

interface RoundScorecardProps {
  round: Round;
  teeBox?: string | null;
  edits?: ScorecardEdits;
  pick?: ScorecardPick;
  toCheck?: readonly number[];
  action?: ReactNode;
  className?: string;
}

function RoundScorecard({ round, teeBox, edits, pick, toCheck, action, className }: RoundScorecardProps) {
  const courseLine = [courseLabel(round.course?.name), round.course?.location].filter(Boolean).join(" · ");

  return (
    <ScorecardCard data-slot="round-scorecard" bar={courseLine} barOnPhone={!pick} action={action} className={className}>
      {(nine) =>
        nine && pick ? (
          <ScorecardTable round={round} teeBox={teeBox} pick={pick} toCheck={toCheck} nine={nine} />
        ) : (
          <ScorecardTable round={round} teeBox={teeBox} edits={edits} toCheck={toCheck} nine={nine} />
        )
      }
    </ScorecardCard>
  );
}

export { RoundScorecard };
