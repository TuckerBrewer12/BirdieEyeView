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
        peakIndex={lifetime.peakIndex}
        empty={EMPTY}
      />
      <HandicapTrendCard
        trend={year.handicapTrend}
        handicapIndex={laterCareer.handicapIndex}
        peakIndex={year.peakIndex}
        empty={EMPTY}
      />
      <HandicapTrendCard
        trend={lifetime.handicapTrend.map((point) => ({
          ...point,
          handicapIndex: point.handicapIndex != null ? point.handicapIndex - 9 : null,
        }))}
        handicapIndex={-2}
        peakIndex={lifetime.peakIndex != null ? lifetime.peakIndex - 9 : null}
        empty={EMPTY}
        compact
      />
      <HandicapTrendCard trend={lifetime.handicapTrend.slice(0, 2)} handicapIndex={null} peakIndex={null} empty={EMPTY} />
      <HandicapTrendCard trend={[]} handicapIndex={8.4} peakIndex={null} empty={EMPTY} />
    </>
  );
}
