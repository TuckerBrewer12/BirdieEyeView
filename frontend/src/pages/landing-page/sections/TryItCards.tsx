import { Upload } from "lucide-react";
import {
  Alert,
  AlertDescription,
  Button,
  Card,
  CardContent,
  CardFactsForm,
  FileChip,
  PlayerPicker,
  ScanProgress,
  ScanReport,
} from "@/brand";
import { SCAN_STEPS, type PlayerChoice } from "@/domain/scan";
import type { TryItYourselfViewModel } from "../useTryItYourselfViewModel";

interface TryItCardProps {
  viewModel: TryItYourselfViewModel;
  previewUrl: string | null;
}

export function ScanningCard({ viewModel, previewUrl }: TryItCardProps) {
  return (
    <Card className="py-0">
      <ScanProgress photoUrl={previewUrl} label={viewModel.phaseLabel} steps={SCAN_STEPS.length} phase={viewModel.phase} />
    </Card>
  );
}

export function SetupCard({ viewModel, photo, previewUrl }: TryItCardProps & { photo: File }) {
  return (
    <Card data-slot="try-it-setup">
      <CardContent className="flex flex-col gap-4">
        <FileChip
          name={photo.name}
          sizeBytes={photo.size}
          previewUrl={previewUrl}
          onClear={viewModel.reset}
        />
        <CardFactsForm card={viewModel.card} onChange={viewModel.setCard} idPrefix="try-it" />
        {viewModel.error && (
          <Alert tone="danger">
            <AlertDescription>
              {viewModel.error}
              {viewModel.report.available && (
                <>
                  {" "}
                  <ScanReport
                    status={viewModel.report.status}
                    error={viewModel.report.error}
                    onSend={viewModel.report.submit}
                  />
                </>
              )}
            </AlertDescription>
          </Alert>
        )}
        <Button size="lg" onClick={viewModel.extract}>
          <Upload data-icon="inline-start" />
          Scan my scorecard
        </Button>
      </CardContent>
    </Card>
  );
}

export function PlayerCard({ viewModel, choice }: { viewModel: TryItYourselfViewModel; choice: PlayerChoice }) {
  return (
    <Card data-slot="try-it-player">
      <CardContent>
        <PlayerPicker
          players={choice.players}
          selected={choice.selected}
          onSelect={viewModel.selectPlayer}
          onConfirm={viewModel.confirmPlayer}
          onBack={viewModel.backToCard}
        />
      </CardContent>
    </Card>
  );
}
