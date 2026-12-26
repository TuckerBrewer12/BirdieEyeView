import { Card, CardContent, PlayerPicker } from "@/brand";
import type { PlayerChoice } from "@/domain/scan";

interface ScanPlayerStepProps {
  choice: PlayerChoice;
  onSelect: (player: number) => void;
  onConfirm: () => void;
  onBack: () => void;
}

export function ScanPlayerStep({ choice, onSelect, onConfirm, onBack }: ScanPlayerStepProps) {
  return (
    <Card data-slot="scan-player" className="w-full max-w-xl">
      <CardContent>
        <PlayerPicker
          players={choice.players}
          selected={choice.selected}
          onSelect={onSelect}
          onConfirm={onConfirm}
          onBack={onBack}
        />
      </CardContent>
    </Card>
  );
}
