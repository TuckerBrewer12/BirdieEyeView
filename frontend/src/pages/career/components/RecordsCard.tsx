import { Bird, ChevronRight, CircleDot, Flag, Flame, Medal, Target, type LucideIcon } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle, Collection, RecordBadge, RowButton } from "@/brand";
import { cn } from "@/brand/cn";
import type { CareerRecord, RecordKind } from "../model";
import { RECORD_LABEL, eventDetail, recordValue } from "../present";

interface RecordsCardProps {
  records: CareerRecord[];
  onOpenRound: (roundId: string) => void;
  className?: string;
}

const ROW = "flex w-full items-center gap-3 py-2.5 text-left";

const RECORD_ICON: Record<RecordKind, LucideIcon> = {
  "lowest-round": Flag,
  "most-birdies": Bird,
  "most-gir": Target,
  "fewest-putts": CircleDot,
  "birdie-streak": Flame,
  "par-streak": Medal,
};

export function RecordsCard({ records, onOpenRound, className }: RecordsCardProps) {
  return (
    <Card data-slot="records-card" className={className}>
      <CardHeader>
        <CardTitle>Round Records</CardTitle>
      </CardHeader>
      <CardContent>
        <Collection
          layout="divided"
          items={records}
          keyFor={(record) => record.kind}
          renderItem={(record) => {
            const roundId = record.event?.roundId ?? null;
            const body = (
              <>
                <RecordBadge icon={RECORD_ICON[record.kind]} tone="good" label={RECORD_LABEL[record.kind]} size="lg" />
                <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-sm font-medium text-foreground">{RECORD_LABEL[record.kind]}</span>
                  <span className="truncate text-xs text-muted-foreground">{eventDetail(record.event) ?? "—"}</span>
                </span>
                <span className="text-lg font-bold tabular-nums text-foreground">{recordValue(record.value)}</span>
                <ChevronRight aria-hidden className={cn("size-4 shrink-0 text-muted-foreground", !roundId && "invisible")} />
              </>
            );
            return roundId ? (
              <RowButton
                data-slot="record-row"
                className={cn(ROW, "rounded-md hover:bg-muted/strong focus-visible:outline-2 focus-visible:outline-ring")}
                onClick={() => onOpenRound(roundId)}
              >
                {body}
              </RowButton>
            ) : (
              <div data-slot="record-row" className={ROW}>
                {body}
              </div>
            );
          }}
        />
      </CardContent>
    </Card>
  );
}
