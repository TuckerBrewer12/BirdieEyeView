import { Card, StatLabel, StatNote, StatValue, TallyMarks, TickerNumber } from "@/brand";
import { cn } from "@/brand/cn";
import type { AppCounts } from "../model";
import { tallyNote, userFacts } from "../present";

export function AppCountsCard({ counts, className }: { counts: AppCounts; className?: string }) {
  return (
    <Card
      data-slot="app-counts-card"
      render={<section aria-label="Users and scans" />}
      size="lg"
      className={cn("gap-6 px-5 md:flex-row md:gap-10", className)}
    >
      <div className="flex flex-col gap-1.5 md:w-65 md:shrink-0">
        <StatLabel tone="quiet">Users</StatLabel>
        <StatValue size="hero">
          <TickerNumber value={counts.users} />
        </StatValue>
        <dl className="mt-2 flex flex-col gap-1 text-body">
          {userFacts(counts).map(({ label, value }) => (
            <div key={label} className="flex justify-between gap-3">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="font-semibold tabular-nums">{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <StatLabel tone="quiet">Scans</StatLabel>
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1">
          <StatValue size="card-sm" className="flex items-baseline gap-1.5 text-status-success">
            <TickerNumber value={counts.scansWorked} />
            <span className="text-body font-semibold">worked</span>
          </StatValue>
          <StatValue size="card-sm" className="flex items-baseline gap-1.5 text-status-danger">
            <TickerNumber value={counts.scansFailed} />
            <span className="text-body font-semibold">failed</span>
          </StatValue>
        </div>
        {counts.recentScans.length > 0 && <TallyMarks marks={counts.recentScans} />}
        <StatNote>{tallyNote(counts)}</StatNote>
      </div>
    </Card>
  );
}
