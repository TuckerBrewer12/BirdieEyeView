import type { RoundFormat } from "@/domain";
import { Field, FieldLabel } from "./Field";
import { ToggleGroup, ToggleGroupItem } from "./ToggleGroup";

const FORMATS: readonly RoundFormat[] = [18, 9];

interface RoundFormatPickerProps {
  format: RoundFormat;
  onChange: (format: RoundFormat) => void;
  label?: string;
}

function RoundFormatPicker({ format, onChange, label = "Holes" }: RoundFormatPickerProps) {
  return (
    <Field data-slot="round-format-picker">
      <FieldLabel>{label}</FieldLabel>
      <ToggleGroup
        look="boxed"
        fill
        aria-label={label}
        value={[String(format)]}
        onValueChange={(values) => {
          const picked = FORMATS.find((option) => String(option) === values[0]);
          if (picked) onChange(picked);
        }}
      >
        {FORMATS.map((option) => (
          <ToggleGroupItem key={option} value={String(option)}>
            {option} holes
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </Field>
  );
}

export { RoundFormatPicker };
export type { RoundFormatPickerProps };
