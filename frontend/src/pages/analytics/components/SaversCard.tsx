import { Card, CardTitle, Meter } from "@/brand";
import type { GoalStanding } from "../profileModel";
import { saverShareLabel, saverStrokes, saversGoalNote, saversHeading } from "../profilePresent";

export function SaversCard({ goal }: { goal: GoalStanding }) {
  const heading = saversHeading(goal);
  const savers = goal.savers;
  if (!heading || savers.length === 0) return null;
  return (
    <section data-slot="savers" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 px-1">
        <CardTitle level={2} className="text-subhead font-bold">
          {heading}
        </CardTitle>
        <span className="text-body-lg text-foreground-secondary">{saversGoalNote(goal.target)}</span>
      </div>
      <Card className="grid grid-cols-1 gap-px bg-border py-0 md:grid-cols-3">
        {savers.map((saver) => (
          <div key={saver.kind} data-slot="saver" className="flex flex-col gap-2.5 bg-card px-4 py-3.5 md:px-5 md:py-4">
            <div className="flex items-center gap-3">
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="text-base font-semibold">{saver.headline}</span>
                <span className="text-body-sm text-muted-foreground md:hidden">{saver.detail}</span>
              </div>
              <b className="text-title whitespace-nowrap text-primary">{saverStrokes(saver)}</b>
            </div>
            <span className="hidden text-body text-muted-foreground md:block">{saver.detail}</span>
            <Meter
              className="hidden md:block"
              size="sm"
              value={saver.shareOfGap}
              aria-label={saverShareLabel(saver)}
            />
          </div>
        ))}
      </Card>
    </section>
  );
}
