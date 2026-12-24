import { cn } from "@/brand/cn";
import type { DashboardPageViewModel } from "../useDashboardPageViewModel";
import { firstNameOf, greetingFor } from "../present";
import { BestRoundCard, GoalCard, ScoreMixCard, ScoringAverageCard } from "./DashboardCards";
import { RecentRounds } from "./RecentRounds";
import { GreetingHeader } from "./GreetingHeader";
import { FirstRoundCard } from "./FirstRoundCard";
import { LastRoundCard } from "./LastRoundCard";

export function DashboardLayout({ vm, compact = false }: { vm: DashboardPageViewModel; compact?: boolean }) {
  const bestRound = <BestRoundCard compact={compact} best={vm.best} />;
  const fullRow = compact ? "col-span-2" : undefined;

  return (
    <div className={cn("flex flex-col", compact ? "gap-3" : "max-w-240 gap-4")}>
      <GreetingHeader
        compact={compact}
        greeting={greetingFor()}
        name={firstNameOf(vm.user)}
        handicap={vm.handicap}
        handicapLine={vm.handicapLine}
        onHandicapClick={vm.openHandicapSheet}
      />

      {vm.hasRounds ? (
        <>
          {vm.lastRound && <LastRoundCard compact={compact} round={vm.lastRound} />}

          <div className={cn("grid", compact ? "grid-cols-2 gap-3" : "grid-cols-dashboard-cards gap-4")}>
            <ScoringAverageCard
              compact={compact}
              average={vm.scoringAverage.average}
              change={vm.scoringAverage.change}
              verdict={vm.scoringAverage.verdict}
              line={vm.averageLine}
            />
            {compact && bestRound}
            <ScoreMixCard compact={compact} mix={vm.recentMix} className={fullRow} />
            {!compact && bestRound}
            <GoalCard compact={compact} goal={vm.goal} className={fullRow} />
          </div>

          <RecentRounds compact={compact} rounds={vm.recentRounds} />
        </>
      ) : (
        <FirstRoundCard compact={compact} />
      )}
    </div>
  );
}
