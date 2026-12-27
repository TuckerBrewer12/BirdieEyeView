import { useState } from "react";
import { CardFactsForm } from "@/brand/components/CardFactsForm";
import { NO_CARD_FACTS, type CardFacts } from "@/domain";

export default function CardFactsFormPreview() {
  const [blank, setBlank] = useState<CardFacts>(NO_CARD_FACTS);
  const [filled, setFilled] = useState<CardFacts>({
    name: "Tucker",
    holes: 9,
    writtenAs: "toPar",
    putts: true,
    shotsToGreen: true,
    rowOrder: ["score", "shots", "putts"],
    nameRow: "score",
  });
  return (
    <div className="flex max-w-lg flex-col gap-10">
      <CardFactsForm card={blank} onChange={(patch) => setBlank({ ...blank, ...patch })} idPrefix="blank" />
      <CardFactsForm card={filled} onChange={(patch) => setFilled({ ...filled, ...patch })} idPrefix="filled" />
      <CardFactsForm
        card={blank}
        onChange={(patch) => setBlank({ ...blank, ...patch })}
        idPrefix="fixed"
        fixedHoles="Two photos, 18 holes"
      />
    </div>
  );
}
