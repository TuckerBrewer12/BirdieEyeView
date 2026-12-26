import type { PlayedNine } from "@/domain";
import { Field, FieldLabel } from "./Field";
import { ToggleGroup, ToggleGroupItem } from "./ToggleGroup";

const NINES: readonly { nine: PlayedNine; label: string }[] = [
  { nine: "front", label: "Front nine" },
  { nine: "back", label: "Back nine" },
];

interface PlayedNinePickerProps {
  nine: PlayedNine;
  onChange: (nine: PlayedNine) => void;
}

function PlayedNinePicker({ nine, onChange }: PlayedNinePickerProps) {
  return (
    <Field data-slot="played-nine-picker">
      <FieldLabel>Nine played</FieldLabel>
      <ToggleGroup
        look="boxed"
        fill
        aria-label="Nine played"
        value={[nine]}
        onValueChange={(values) => {
          const picked = NINES.find((option) => option.nine === values[0]);
          if (picked) onChange(picked.nine);
        }}
      >
        {NINES.map((option) => (
          <ToggleGroupItem key={option.nine} value={option.nine}>
            {option.label}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </Field>
  );
}

export { PlayedNinePicker };
export type { PlayedNinePickerProps };
