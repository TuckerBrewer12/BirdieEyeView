import { RoundFormatTag } from "@/brand/components/RoundFormatTag";

export default function RoundFormatTagPreview() {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Twilight Nine</span>
        <RoundFormatTag format={9} />
      </div>
      <div className="flex items-center gap-2">
        <span className="text-body-lg font-semibold text-foreground">Half Moon Bay</span>
        <RoundFormatTag format={18} />
      </div>
    </div>
  );
}
