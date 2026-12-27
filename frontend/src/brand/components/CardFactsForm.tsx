import { cardRows, nameRowOf, type CardFacts } from "@/domain";
import { CardRowOrder } from "./CardRowOrder";
import { CheckChip } from "./CheckChip";
import { Field, FieldLabel } from "./Field";
import { Input } from "./Input";
import { RoundFormatPicker } from "./RoundFormatPicker";
import { ToggleGroup, ToggleGroupItem } from "./ToggleGroup";

interface CardFactsFormProps {
  card: CardFacts;
  onChange: (patch: Partial<CardFacts>) => void;
  idPrefix?: string;
  fixedHoles?: string;
}

function CardFactsForm({ card, onChange, idPrefix = "card", fixedHoles }: CardFactsFormProps) {
  const rows = cardRows(card);
  return (
    <div data-slot="card-facts-form" className="flex flex-col gap-4">
      <Field>
        <FieldLabel htmlFor={`${idPrefix}-name`}>Your name on the card</FieldLabel>
        <Input
          id={`${idPrefix}-name`}
          autoComplete="off"
          placeholder="e.g. Tucker"
          value={card.name}
          onChange={(event) => onChange({ name: event.target.value })}
        />
      </Field>
      {fixedHoles ? (
        <p data-slot="fixed-holes" className="text-body font-semibold text-foreground">
          {fixedHoles}
        </p>
      ) : (
        <RoundFormatPicker format={card.holes} onChange={(holes) => onChange({ holes })} />
      )}
      <Field>
        <FieldLabel>Scores written as</FieldLabel>
        <ToggleGroup
          look="boxed"
          fill
          aria-label="Scores written as"
          value={[card.writtenAs]}
          onValueChange={(values) => {
            if (values[0] === "strokes" || values[0] === "toPar") onChange({ writtenAs: values[0] });
          }}
        >
          <ToggleGroupItem value="strokes">
            Strokes <span className="font-normal text-muted-foreground">4 5 3</span>
          </ToggleGroupItem>
          <ToggleGroupItem value="toPar">
            To par <span className="font-normal text-muted-foreground">+1 −1 E</span>
          </ToggleGroupItem>
        </ToggleGroup>
      </Field>
      <div role="group" aria-label="Also on the card" className="flex flex-wrap items-center gap-2">
        <span aria-hidden className="w-full text-body font-semibold text-foreground md:mr-1 md:w-auto">
          Also on the card
        </span>
        <CheckChip checked={card.putts} onCheckedChange={(putts) => onChange({ putts })}>
          Putts
        </CheckChip>
        <CheckChip checked={card.shotsToGreen} onCheckedChange={(shotsToGreen) => onChange({ shotsToGreen })}>
          Shots to green
        </CheckChip>
      </div>
      {rows.length > 1 && (
        <CardRowOrder
          rows={rows}
          nameRow={nameRowOf(card)}
          onChange={(rowOrder, nameRow) => onChange({ rowOrder, nameRow })}
        />
      )}
    </div>
  );
}

export { CardFactsForm };
