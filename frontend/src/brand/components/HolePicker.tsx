import * as React from "react";
import { Button } from "@/brand/components/Button";
import { Input } from "@/brand/components/Input";
import { Sheet, SheetClose, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/brand/components/Sheet";
import { ToggleGroup, ToggleGroupItem } from "@/brand/components/ToggleGroup";
import { girRuledOut, type HoleScore } from "@/domain";

const GIR_CHOICE = "h-11 px-5 text-body-lg font-semibold";

const STROKES = [1, 2, 3, 4, 5, 6, 7, 8, 9];
const PUTTS = [0, 1, 2, 3];
const MORE_STROKES = 10;
const MORE_PUTTS = 4;

interface HolePickerProps {
  open: boolean;
  hole: HoleScore | null;
  previousHole: number | null;
  nextHole: number | null;
  onClose: () => void;
  onStep: (step: 1 | -1) => void;
  onPickStrokes: (strokes: number) => void;
  onTypeStrokes: (strokes: number | null) => void;
  onPickPutts: (putts: number) => void;
  onTypePutts: (putts: number | null) => void;
  onGirChange: (gir: boolean | null) => void;
  contained?: boolean;
  initialFocus?: boolean;
}

function parseCount(text: string): number | null | undefined {
  if (text === "") return null;
  const value = Number.parseInt(text, 10);
  return Number.isNaN(value) ? undefined : value;
}

function holeButton(hole: number): HTMLElement | null {
  return document.querySelector<HTMLElement>(`[data-pick-hole="${hole}"]`);
}

function NumberChoice({ label, picked, onClick }: { label: string; picked: boolean; onClick: () => void }) {
  return (
    <Button
      variant={picked ? "default" : "outline"}
      aria-pressed={picked}
      onClick={onClick}
      className="h-13 rounded-xl px-0 text-xl font-bold md:h-13"
    >
      {label}
    </Button>
  );
}

function CountChoices({
  name,
  choices,
  more,
  value,
  onPick,
  onType,
}: {
  name: string;
  choices: readonly number[];
  more: number;
  value: number | null;
  onPick: (value: number) => void;
  onType: (value: number | null) => void;
}) {
  const [typing, setTyping] = React.useState(false);
  const field = React.useRef<HTMLInputElement>(null);
  const showField = typing || (value != null && value >= more);

  React.useEffect(() => {
    if (typing) field.current?.focus();
  }, [typing]);

  return (
    <div role="group" aria-label={name} className="flex flex-col gap-2">
      <div className="text-body-lg font-semibold text-foreground">{name}</div>
      <div className="grid grid-cols-5 gap-2">
        {choices.map((choice) => (
          <NumberChoice
            key={choice}
            label={String(choice)}
            picked={value === choice}
            onClick={() => {
              setTyping(false);
              onPick(choice);
            }}
          />
        ))}
        <NumberChoice
          label={`${more}+`}
          picked={showField}
          onClick={() => {
            if (!showField) {
              setTyping(true);
              return;
            }
            setTyping(false);
            if (value != null && value >= more) onType(null);
          }}
        />
      </div>
      {showField && (
        <Input
          ref={field}
          aria-label={`${name}, ${more} or more`}
          inputMode="numeric"
          autoComplete="off"
          placeholder={String(more)}
          value={value ?? ""}
          onFocus={() => setTyping(true)}
          onChange={(e) => {
            const parsed = parseCount(e.target.value);
            setTyping(true);
            if (parsed !== undefined) onType(parsed);
          }}
          className="w-28"
        />
      )}
    </div>
  );
}

function HolePicker({
  open,
  hole,
  previousHole,
  nextHole,
  onClose,
  onStep,
  onPickStrokes,
  onTypeStrokes,
  onPickPutts,
  onTypePutts,
  onGirChange,
  contained = false,
  initialFocus,
}: HolePickerProps) {
  const returnTo = React.useRef<HTMLElement | null>(null);
  const girLabel = React.useId();
  const ruledOut = hole != null && girRuledOut(hole.strokes, hole.putts, hole.par);
  const facts = hole ? [hole.par != null ? `Par ${hole.par}` : null, hole.handicap != null ? `Hcp ${hole.handicap}` : null] : [];

  return (
    <Sheet
      open={open}
      modal={!contained}
      onOpenChange={(next) => {
        if (next) return;
        returnTo.current = hole ? holeButton(hole.hole) : null;
        onClose();
      }}
    >
      <SheetContent
        side="bottom"
        contained={contained}
        showCloseButton={false}
        initialFocus={initialFocus}
        finalFocus={returnTo}
        className="gap-4 px-5"
      >
        {hole && (
          <div key={hole.hole} data-slot="hole-picker" className="flex flex-col gap-4">
            <div className="flex items-center justify-between gap-3">
              <SheetHeader className="min-h-0 p-0">
                <SheetTitle className="text-name font-bold">Hole {hole.hole}</SheetTitle>
                {facts.some(Boolean) && (
                  <SheetDescription className="text-body text-foreground-secondary">
                    {facts.filter(Boolean).join(" · ")}
                  </SheetDescription>
                )}
              </SheetHeader>
              <SheetClose render={<Button variant="outline" />}>Done</SheetClose>
            </div>

            <CountChoices
              name="Score"
              choices={STROKES}
              more={MORE_STROKES}
              value={hole.strokes}
              onPick={onPickStrokes}
              onType={onTypeStrokes}
            />
            <CountChoices
              name="Putts"
              choices={PUTTS}
              more={MORE_PUTTS}
              value={hole.putts}
              onPick={onPickPutts}
              onType={onTypePutts}
            />

            <div className="flex items-center justify-between gap-3">
              <span id={girLabel} className="text-body-lg font-semibold text-foreground">
                Green in regulation
              </span>
              <ToggleGroup
                aria-labelledby={girLabel}
                className="h-auto"
                value={hole.gir === true ? ["hit"] : hole.gir === false ? ["missed"] : []}
                onValueChange={(values: string[]) =>
                  onGirChange(values[0] === "hit" ? true : values[0] === "missed" ? false : null)
                }
              >
                <ToggleGroupItem value="hit" disabled={ruledOut} className={GIR_CHOICE}>
                  Hit
                </ToggleGroupItem>
                <ToggleGroupItem value="missed" className={GIR_CHOICE}>
                  Missed
                </ToggleGroupItem>
              </ToggleGroup>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              {previousHole != null && (
                <Button variant="outline" size="lg" className="col-start-1" onClick={() => onStep(-1)}>
                  Hole {previousHole}
                </Button>
              )}
              {nextHole != null && (
                <Button size="lg" className="col-start-2" onClick={() => onStep(1)}>
                  Hole {nextHole}
                </Button>
              )}
            </div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

export { HolePicker };
export type { HolePickerProps };
