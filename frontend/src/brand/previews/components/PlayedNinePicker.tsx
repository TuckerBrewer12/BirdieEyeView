import { useState } from "react";
import { PlayedNinePicker } from "@/brand/components/PlayedNinePicker";
import type { PlayedNine } from "@/domain";

export default function PlayedNinePickerPreview() {
  const [front, setFront] = useState<PlayedNine>("front");
  const [back, setBack] = useState<PlayedNine>("back");
  return (
    <div className="flex max-w-lg flex-col gap-8">
      <PlayedNinePicker nine={front} onChange={setFront} />
      <PlayedNinePicker nine={back} onChange={setBack} />
    </div>
  );
}
