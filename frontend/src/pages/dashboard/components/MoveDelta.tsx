import { StatDelta } from "@/brand";
import { moveOf } from "@/domain";
import type { ChangeVerdict } from "../model";

interface MoveDeltaProps {
  change: number | null;
  verdict: ChangeVerdict | null;
  pill?: boolean;
  className?: string;
}

export function MoveDelta({ change, verdict, pill = false, className }: MoveDeltaProps) {
  const move = moveOf(change);
  return (
    <StatDelta direction={move.direction} tone={verdict ?? "neutral"} pill={pill} className={className}>
      {move.amount}
    </StatDelta>
  );
}
