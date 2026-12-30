import { PageTitle } from "@/brand";
import type { Career, CareerWindowFigures } from "../model";
import { noRoundsInWindow, totalsTitle } from "../present";
import type { CareerPageViewModel } from "../useCareerPageViewModel";
import { CareerMilestones } from "./CareerMilestones";
import { CareerWindowPicker } from "./CareerWindowPicker";
import { HandicapTrendCard } from "./HandicapTrendCard";
import { PlayerProfileCard } from "./PlayerProfileCard";
import { RecordsCard } from "./RecordsCard";
import { ScoreMixCard } from "./ScoreMixCard";
import { TotalsCard } from "./TotalsCard";

export interface CareerLayoutProps {
  vm: CareerPageViewModel;
  career: Career;
  figures: CareerWindowFigures;
  onOpenRound: (roundId: string) => void;
}

export function CareerDesktopLayout({ vm, career, figures, onOpenRound }: CareerLayoutProps) {
  return (
    <div className="flex flex-col gap-6 pb-12">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <PageTitle size="lg">Career</PageTitle>
        <CareerWindowPicker value={vm.timeWindow} onChange={vm.setTimeWindow} windowDays={career.windowDays} />
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <HandicapTrendCard
          className="lg:col-span-2"
          trend={figures.handicapTrend}
          handicapIndex={career.handicapIndex}
          peakIndex={figures.peakIndex}
          empty={noRoundsInWindow(career.windowDays)}
        />
        <PlayerProfileCard profile={career.profile} />
        <div className="flex flex-col gap-5">
          <ScoreMixCard mix={career.scoreMix} holesPlayed={career.holesPlayed} />
          <TotalsCard className="flex-1" title={totalsTitle(vm.timeWindow)} totals={figures.totals} />
        </div>
        <RecordsCard records={figures.records} onOpenRound={onOpenRound} />
        <CareerMilestones vm={vm} career={career} figures={figures} onOpenRound={onOpenRound} />
      </div>
    </div>
  );
}
