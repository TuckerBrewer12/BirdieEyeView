import { useState } from "react";
import { RoundFormatPicker } from "@/brand/components/RoundFormatPicker";
import type { RoundFormat } from "@/domain";

export default function RoundFormatPickerPreview() {
  const [eighteen, setEighteen] = useState<RoundFormat>(18);
  const [nine, setNine] = useState<RoundFormat>(9);
  const [course, setCourse] = useState<RoundFormat>(18);
  return (
    <div className="flex max-w-lg flex-col gap-8">
      <RoundFormatPicker format={eighteen} onChange={setEighteen} />
      <RoundFormatPicker format={nine} onChange={setNine} />
      <RoundFormatPicker label="Course holes" format={course} onChange={setCourse} />
    </div>
  );
}
