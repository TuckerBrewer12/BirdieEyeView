import { Card } from "@/brand/components/Card";
import { Collection } from "@/brand/components/Collection";
import { RoundPreview } from "@/brand/components/RoundPreview";
import { Round } from "@/domain";
import type { RecordMark } from "@/domain/records";
import { populatedNines, populatedRounds, populatedUnfinished } from "@/testing/fixtures/rounds";

const [overPar, evenPar, best, unlinked] = populatedRounds.map(Round.fromSummary);
const [nine] = populatedNines.map(Round.fromSummary);
const [fourteen, , fourOfNine] = populatedUnfinished.map(Round.fromSummary);

const RECORDS: Partial<Record<string, RecordMark[]>> = {
  [best.id]: [
    { kind: "lowest-score", value: 69 },
    { kind: "fewest-putts", value: 28 },
  ],
  [unlinked.id]: [
    { kind: "highest-score", value: 85 },
    { kind: "most-putts", value: 36 },
  ],
};

export default function RoundPreviewPreview() {
  return (
    <>
      <RoundPreview round={best} variant="highlight" onClick={() => {}} />
      <RoundPreview round={evenPar} variant="highlight" onClick={() => {}} />
      <RoundPreview round={overPar} variant="highlight" onClick={() => {}} />
      <RoundPreview round={null} variant="highlight" />
      <Card className="gap-0 py-0">
        <Collection
          layout="divided"
          items={[overPar, fourteen, nine, fourOfNine, best, unlinked]}
          keyFor={(round) => round.id}
          renderItem={(round) => (
            <RoundPreview round={round} records={RECORDS[round.id]} onClick={() => {}} onLinkClick={() => {}} />
          )}
        />
      </Card>
      <Collection
        layout="divided"
        className="overflow-hidden rounded-xl border border-border bg-card"
        items={[overPar, fourteen, evenPar, unlinked]}
        keyFor={(round) => round.id}
        renderItem={(round) => <RoundPreview variant="history" round={round} />}
      />
      <Card className="gap-0 py-0">
        <Collection
          layout="divided"
          items={[overPar, fourteen, nine, fourOfNine, evenPar, best, unlinked]}
          keyFor={(round) => round.id}
          renderItem={(round) => <RoundPreview variant="compact" round={round} onClick={() => {}} />}
        />
      </Card>
      <Card className="w-preview gap-0 py-0">
        <Collection
          layout="divided"
          items={[overPar, fourteen, nine, evenPar, best]}
          keyFor={(round) => round.id}
          renderItem={(round) => <RoundPreview variant="compact" layout="stacked" round={round} onClick={() => {}} />}
        />
      </Card>
      <Card className="w-preview px-4">
        <RoundPreview variant="summary" round={overPar} />
      </Card>
      <Card className="w-preview px-4">
        <RoundPreview variant="summary" round={nine} />
      </Card>
      <Card className="w-preview px-4">
        <RoundPreview variant="summary" round={fourteen} />
      </Card>
      <Card className="w-preview px-4">
        <RoundPreview variant="summary" holes="strip" frame="none" round={overPar} />
      </Card>
    </>
  );
}
