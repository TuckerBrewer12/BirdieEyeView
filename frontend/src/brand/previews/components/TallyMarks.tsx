import { TallyMarks } from "@/brand/components/TallyMarks";

const mixed = Array.from({ length: 37 }, (_, i) => ![3, 4, 12, 24, 35].includes(i));

export default function TallyMarksPreview() {
  return (
    <div className="flex w-80 flex-col gap-6">
      <TallyMarks marks={[true]} />
      <TallyMarks marks={[true, true, false, true, true]} />
      <TallyMarks marks={mixed} />
    </div>
  );
}
