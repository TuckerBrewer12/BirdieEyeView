import type { ReactNode } from "react";
import { ChevronRight } from "lucide-react";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Collection,
  RowButton,
  StatusTag,
} from "@/brand";
import { cn } from "@/brand/cn";
import type { Milestone } from "../model";
import { ACHIEVED, NEXT_TAG, milestoneKey, milestoneLabel } from "../present";

interface MilestonesCardProps {
  title: string;
  milestones: Milestone[];
  next?: Milestone | null;
  note?: string | null;
  empty?: string;
  onOpenRound: (roundId: string) => void;
  controls?: ReactNode;
  className?: string;
}

const ROW = "flex h-milestone-row w-full items-center gap-2.5 text-left";

function dotClass(milestone: Milestone, isNext: boolean): string {
  if (isNext) return "border-2 border-primary";
  return milestone.achieved ? "bg-primary" : "bg-border";
}

function labelClass(milestone: Milestone, isNext: boolean): string {
  if (isNext) return "font-semibold text-foreground";
  return milestone.achieved ? "font-medium text-foreground" : "text-muted-foreground";
}

export function MilestonesCard({
  title,
  milestones,
  next = null,
  note,
  empty,
  onOpenRound,
  controls,
  className,
}: MilestonesCardProps) {
  return (
    <Card data-slot="milestones-card" className={cn("@container", className)}>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {note && <CardDescription>{note}</CardDescription>}
        {controls != null && <CardAction wrap>{controls}</CardAction>}
      </CardHeader>
      <CardContent>
        <Collection
          className="grid grid-cols-1 gap-x-6 gap-y-0 @md:grid-cols-2"
          items={milestones}
          keyFor={milestoneKey}
          empty={empty}
          renderItem={(milestone) => {
            const isNext = milestone === next;
            const body = (
              <>
                <span aria-hidden className={cn("size-2 shrink-0 rounded-full", dotClass(milestone, isNext))} />
                <span className={cn("min-w-0 flex-1 truncate text-sm", labelClass(milestone, isNext))}>
                  {milestoneLabel(milestone)}
                </span>
                {milestone.achieved && <span className="sr-only">{ACHIEVED}</span>}
              </>
            );
            const roundId = milestone.achieved ? milestone.roundId : null;
            if (roundId) {
              return (
                <RowButton
                  data-slot="milestone-row"
                  data-achieved="true"
                  className={cn(ROW, "rounded-md hover:bg-muted/strong focus-visible:outline-2 focus-visible:outline-ring")}
                  onClick={() => onOpenRound(roundId)}
                >
                  {body}
                  <ChevronRight aria-hidden className="size-4 shrink-0 text-muted-foreground" />
                </RowButton>
              );
            }
            return (
              <div
                data-slot="milestone-row"
                data-achieved={String(milestone.achieved)}
                data-next={isNext ? "true" : undefined}
                className={cn(ROW, isNext && "-mx-2 rounded-md bg-muted/half px-2")}
              >
                {body}
                {isNext ? (
                  <StatusTag tone="outline">{NEXT_TAG}</StatusTag>
                ) : (
                  <span aria-hidden className="size-4 shrink-0" />
                )}
              </div>
            );
          }}
        />
      </CardContent>
    </Card>
  );
}
