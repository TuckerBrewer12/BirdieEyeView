import { useState } from "react";
import { PlayerPicker } from "@/brand/components/PlayerPicker";
import { playerChoiceOf } from "@/domain/scan";
import { cardPlayers } from "@/testing/fixtures/scan";

const eighteenHoles = cardPlayers.map((option) => ({
  ...option,
  holes: [...option.holes, ...option.holes.map((hole) => ({ hole: hole.hole + 9, strokes: null }))],
}));

export default function PlayerPickerPreview() {
  const [nine, setNine] = useState(playerChoiceOf(cardPlayers).selected);
  const [eighteen, setEighteen] = useState(2);
  const [used, setUsed] = useState<number | null>(null);
  const back = () => setUsed(null);
  return (
    <div className="flex max-w-lg flex-col gap-8">
      <PlayerPicker
        players={cardPlayers}
        selected={nine}
        onSelect={setNine}
        onConfirm={() => setUsed(nine)}
        onBack={back}
      />
      <PlayerPicker
        players={eighteenHoles}
        selected={eighteen}
        onSelect={setEighteen}
        onConfirm={() => setUsed(eighteen)}
        onBack={back}
      />
      <p className="text-body text-muted-foreground">Used: {used ?? "none"}</p>
    </div>
  );
}
