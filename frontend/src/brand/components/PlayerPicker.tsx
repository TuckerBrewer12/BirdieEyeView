import { useId } from "react";
import { Radio } from "@base-ui/react/radio";
import { RadioGroup } from "@base-ui/react/radio-group";
import { cn } from "@/brand/cn";
import { formatScorecardFigure } from "@/domain/format";
import {
  CHOOSE_PLAYER_NOTE,
  CHOOSE_PLAYER_TITLE,
  confirmPlayerLabel,
  playerLabel,
  type ScanPlayer,
} from "@/domain/scan";
import { Button } from "./Button";
import { pageTitleVariants } from "./variants";
import { focusRing } from "./variants/focusRing";

interface PlayerPickerProps {
  players: readonly ScanPlayer[];
  selected: number;
  onSelect: (player: number) => void;
  onConfirm: () => void;
  onBack: () => void;
}

function PlayerOption({ option }: { option: ScanPlayer }) {
  const id = useId();
  return (
    <Radio.Root
      value={option.player}
      data-slot="player-option"
      aria-labelledby={`${id}-name`}
      aria-describedby={`${id}-scores`}
      className={cn(
        "group/option flex w-full cursor-pointer flex-col gap-2.5 rounded-xl border border-border bg-card px-4 py-3 outline-none transition-colors hover:bg-muted/half data-[checked]:border-primary data-[checked]:ring-1 data-[checked]:ring-primary data-[checked]:hover:bg-card",
        focusRing,
      )}
    >
      <span className="flex items-center gap-2">
        <span
          aria-hidden
          className="flex size-5 shrink-0 items-center justify-center rounded-full border-2 border-border-strong group-data-[checked]/option:border-primary"
        >
          <Radio.Indicator className="size-2.5 rounded-full bg-primary" />
        </span>
        <span id={`${id}-name`} className="text-body-lg font-semibold text-foreground">
          {playerLabel(option.player)}
        </span>
      </span>
      <span id={`${id}-scores`} className="grid grid-cols-9 gap-x-1 gap-y-2 text-center">
        {option.holes.map((hole) => (
          <span key={hole.hole} data-slot="player-hole" className="flex flex-col">
            <span className="text-meta text-muted-foreground">{hole.hole}</span>
            <span className="text-body font-semibold text-foreground tabular-nums">
              {formatScorecardFigure(hole.strokes)}
            </span>
          </span>
        ))}
      </span>
    </Radio.Root>
  );
}

function PlayerPicker({ players, selected, onSelect, onConfirm, onBack }: PlayerPickerProps) {
  return (
    <div data-slot="player-picker" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 className={pageTitleVariants({ size: "compact" })}>{CHOOSE_PLAYER_TITLE}</h2>
        <p className="text-body text-muted-foreground">{CHOOSE_PLAYER_NOTE}</p>
      </div>
      <RadioGroup
        aria-label="Players on the card"
        value={selected}
        onValueChange={(player: number) => onSelect(player)}
        className="flex flex-col gap-2"
      >
        {players.map((option) => (
          <PlayerOption key={option.player} option={option} />
        ))}
      </RadioGroup>
      <div className="flex flex-wrap gap-2">
        <Button onClick={onConfirm}>{confirmPlayerLabel(selected)}</Button>
        <Button variant="outline" onClick={onBack}>
          Back
        </Button>
      </div>
    </div>
  );
}

export { PlayerPicker };
export type { PlayerPickerProps };
