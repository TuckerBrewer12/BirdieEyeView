import { laterCareer, sampleCareer } from "@/testing/fixtures/career";
import { HandicapTrendCard } from "../components/HandicapTrendCard";

const lifetime = sampleCareer.windows.lifetime;
const year = laterCareer.windows.one_year;
const EMPTY = "No rounds in the last 365 days.";

export default function HandicapTrendCardPreview() {
  return (
    <>
      <HandicapTrendCard
        trend={lifetime.handicapTrend}
        handicapIndex={sampleCareer.handicapIndex}
        empty={EMPTY}
      />
      <HandicapTrendCard
        trend={year.handicapTrend}
        handicapIndex={laterCareer.handicapIndex}
        empty={EMPTY}
      />
      <HandicapTrendCard
        trend={lifetime.handicapTrend.map((point) => ({
          ...point,
          handicapIndex: point.handicapIndex != null ? point.handicapIndex - 9 : null,
        }))}
        handicapIndex={-2}
        empty={EMPTY}
        compact
      />
      <HandicapTrendCard trend={lifetime.handicapTrend.slice(0, 2)} handicapIndex={null} empty={EMPTY} />
      <HandicapTrendCard trend={[]} handicapIndex={8.4} empty={EMPTY} />
    </>
  );
}
