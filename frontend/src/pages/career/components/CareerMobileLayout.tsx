import { PageTitle } from "@/brand";
import { EIGHTEEN_HOLE_TITLES, NINE_HOLE_TITLES, noRoundsInWindow, totalsTitle } from "../present";
import type { CareerLayoutProps } from "./CareerDesktopLayout";
import { CareerWindowPicker } from "./CareerWindowPicker";
import { HandicapTrendCard } from "./HandicapTrendCard";
import { PhoneRecordsAndMilestones } from "./PhoneRecordsAndMilestones";
import { PlayerProfileCard } from "./PlayerProfileCard";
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
        empty={noRoundsInWindow(career.windowDays)}
        compact
      />
      <TotalsCard title={totalsTitle(vm.timeWindow)} totals={figures.totals} />
      <ScoreMixCard mix={career.scoreMix} holesPlayed={career.holesPlayed} />
      <PlayerProfileCard profile={career.profile} compact />
      <PhoneRecordsAndMilestones
        figures={figures}
        titles={EIGHTEEN_HOLE_TITLES}
        windowDays={career.windowDays}
        group={vm.milestoneGroup}
        onGroupChange={vm.setMilestoneGroup}
        onOpenRound={onOpenRound}
      />
      <PhoneRecordsAndMilestones
        figures={figures.nineHoles}
        titles={NINE_HOLE_TITLES}
        windowDays={career.windowDays}
        group={vm.nineHoleMilestoneGroup}
        onGroupChange={vm.setNineHoleMilestoneGroup}
        onOpenRound={onOpenRound}
      />
    </div>
  );
}
