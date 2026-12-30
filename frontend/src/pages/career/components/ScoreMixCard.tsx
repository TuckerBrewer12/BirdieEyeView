import { Card, CardAction, CardContent, CardHeader, CardTitle, EmptyNote, ScoreMixBar } from "@/brand";
import type { ScoreMix } from "@/domain";
import { pluralize } from "@/domain/format";

interface ScoreMixCardProps {
  mix: ScoreMix;
  holesPlayed: number;
  className?: string;
}

export function ScoreMixCard({ mix, holesPlayed, className }: ScoreMixCardProps) {
  return (
    <Card data-slot="score-mix-card" className={className}>
      <CardHeader>
        <CardTitle>Career score mix</CardTitle>
        <CardAction className="self-center text-sm text-muted-foreground">{pluralize(holesPlayed, "hole")}</CardAction>
      </CardHeader>
      <CardContent>
        {holesPlayed > 0 ? (
          <ScoreMixBar mix={mix} />
        ) : (
          <EmptyNote className="py-4">No holes scored yet</EmptyNote>
        )}
      </CardContent>
    </Card>
  );
}
