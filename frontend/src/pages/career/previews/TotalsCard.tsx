import { sampleCareer } from "@/testing/fixtures/career";
import { TotalsCard } from "../components/TotalsCard";
import { scoreMixNote, totalsTitle } from "../present";

export default function TotalsCardPreview() {
  const { lifetime, one_year: year } = sampleCareer.windows;
  return (
    <>
      <TotalsCard
        title={totalsTitle("lifetime")}
        mix={lifetime.scoreMix}
        note={scoreMixNote(lifetime.scoreMix, "lifetime")}
        totals={lifetime.totals}
        holeInOnes={lifetime.holeInOnes}
      />
      <TotalsCard
        title={totalsTitle("one_year")}
        mix={year.scoreMix}
        note={scoreMixNote(year.scoreMix, "one_year")}
        totals={year.totals}
        holeInOnes={year.holeInOnes}
      />
      <TotalsCard
        title={totalsTitle("lifetime")}
        mix={{ window: "lifetime", holes: 0, rows: [] }}
        note={null}
        totals={lifetime.totals.map((total) => ({ ...total, value: 0 }))}
        holeInOnes={0}
      />
    </>
  );
}
