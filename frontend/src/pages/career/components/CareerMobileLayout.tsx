import { PageTitle } from "@/brand";
import { noRoundsInWindow, totalsTitle } from "../present";
import type { CareerLayoutProps } from "./CareerDesktopLayout";
import { CareerMilestones } from "./CareerMilestones";
import { CareerWindowPicker } from "./CareerWindowPicker";
import { HandicapTrendCard } from "./HandicapTrendCard";
import { PlayerProfileCard } from "./PlayerProfileCard";
import { RecordsCard } from "./RecordsCard";
import { ScoreMixCard } from "./ScoreMixCard";
import { TotalsCard } from "./TotalsCard";

export function CareerMobileLayout({ vm, career, figures, onOpenRound }: CareerLayoutProps) {
  return (
    <div className="flex flex-col gap-4 pt-2 pb-6">
      <div className="flex flex-col gap-3">
        <PageTitle>Career</PageTitle>
        <CareerWindowPicker value={vm.timeWindow} onChange={vm.setTimeWindow} windowDays={career.windowDays} />
      </div>

      <HandicapTrendCard
        trend={figures.handicapTrend}
        handicapIndex={career.handicapIndex}
        peakIndex={figures.peakIndex}
        empty={noRoundsInWindow(career.windowDays)}
        compact
      />
      <TotalsCard title={totalsTitle(vm.timeWindow)} totals={figures.totals} />
      <ScoreMixCard mix={career.scoreMix} holesPlayed={career.holesPlayed} />
      <PlayerProfileCard profile={career.profile} compact />
      <RecordsCard records={figures.records} onOpenRound={onOpenRound} />
      <CareerMilestones vm={vm} career={career} figures={figures} onOpenRound={onOpenRound} />
    </div>
  );
}
