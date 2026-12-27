import type { ReactNode } from "react";
import { ArrowRight, Camera, Plus } from "lucide-react";
import {
  ActionBar,
  Alert,
  AlertDescription,
  Button,
  Card,
  CardContent,
  Dropzone,
  FileButton,
  PhotoSourceSheet,
  ScanReport,
  type PhotoSource,
} from "@/brand";
import { formatFileSize } from "@/domain";
import type { PhotoNumber } from "@/domain/scanReport";
import { scanFailure } from "../present";
import type { ScanPageViewModel } from "../useScanPageViewModel";
import { ScanCardForm } from "./ScanCardForm";
import { PresetCourseField } from "./PresetCourseField";

type PhotoStep = Pick<
  ScanPageViewModel,
  | "photo"
  | "pickPhoto"
  | "removePhoto"
  | "secondPhoto"
  | "pickSecondPhoto"
  | "removeSecondPhoto"
  | "extract"
  | "error"
  | "photoFailures"
  | "report"
  | "card"
  | "setCard"
  | "courseSearch"
  | "presetCourse"
  | "pickPresetCourse"
  | "clearPresetCourse"
>;

interface ScanPhotoStepProps {
  step: PhotoStep;
  previewUrl: string | null;
  secondPreviewUrl: string | null;
}

type PickNative = (source: PhotoSource) => Promise<File | null>;

const ACCEPT = "image/*,application/pdf";
const ANOTHER_PHOTO = "Try another photo";
const ADD_OTHER_SIDE = "Add the other side";

const READ_CARD = "Read card";
const READ_AGAIN = "Read this photo again";
const READ_BOTH_AGAIN = "Read these photos again";

const readLabel = (step: PhotoStep) => (step.error ? READ_BOTH_AGAIN : READ_CARD);
const readVariant = (step: PhotoStep) => (step.photoFailures.length > 0 ? "outline" : "default");
const replaceVariant = ({ failed }: PairedPhoto) => (failed ? "default" : "secondary");

function ScanFailed({ step }: { step: PhotoStep }) {
  if (!step.error) return null;
  const { title, detail } = scanFailure(step.error, step.photoFailures);
  const { report } = step;
  return (
    <div className="flex flex-col gap-2">
      <Alert tone="warning" role="alert" data-slot="scan-failed" className="px-4 py-3 text-body-lg" iconClassName="size-5">
        <AlertDescription>
          <strong className="block font-semibold md:inline">{title}</strong> {detail}
        </AlertDescription>
      </Alert>
      {report.available && (
        <ScanReport photos={report.photos} status={report.status} error={report.error} onSend={report.submit} />
      )}
    </div>
  );
}

interface PairedPhoto {
  number: PhotoNumber;
  failed: boolean;
  photo: File;
  previewUrl: string | null;
  onPick: (photo: File) => void;
  onRemove: () => void;
}

function pairedPhotos({ step, previewUrl, secondPreviewUrl }: ScanPhotoStepProps): PairedPhoto[] {
  const { photo, secondPhoto } = step;
  if (!photo || !secondPhoto) return [];
  const failed = (number: PhotoNumber) => step.photoFailures.some((failure) => failure.photo === number);
  return [
    { number: 1, failed: failed(1), photo, previewUrl, onPick: step.pickPhoto, onRemove: step.removePhoto },
    {
      number: 2,
      failed: failed(2),
      photo: secondPhoto,
      previewUrl: secondPreviewUrl,
      onPick: step.pickSecondPhoto,
      onRemove: step.removeSecondPhoto,
    },
  ];
}

function PairedPhotoRow({ paired, replace }: { paired: PairedPhoto; replace: ReactNode }) {
  const { number, photo, onRemove } = paired;
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
      <div className="min-w-20 flex-1">
        <p className="text-body font-semibold text-foreground">Photo {number}</p>
        <p className="truncate text-body-sm text-muted-foreground">{photo.name}</p>
      </div>
      <div className="flex gap-2">
        {replace}
        <Button variant="ghost" size="sm" aria-label={`Remove photo ${number}`} onClick={onRemove}>
          Remove
        </Button>
      </div>
    </div>
  );
}

function PairedPhotoWide({ paired }: { paired: PairedPhoto }) {
  const { number, previewUrl, onPick } = paired;
  return (
    <div data-slot="scan-photo" className="flex flex-col gap-2">
      {previewUrl && (
        <img
          src={previewUrl}
          alt={`Your scorecard, ${number} of 2`}
          className="aspect-4/3 w-card-photo rounded-photo bg-muted object-cover"
        />
      )}
      <PairedPhotoRow
        paired={paired}
        replace={
          <FileButton
            variant={replaceVariant(paired)}
            size="sm"
            accept={ACCEPT}
            aria-label={`Replace photo ${number}`}
            onFile={onPick}
          >
            Replace
          </FileButton>
        }
      />
    </div>
  );
}

function PairedPhotoPhone({ paired, pickNative }: { paired: PairedPhoto; pickNative?: PickNative }) {
  const { number, previewUrl, onPick } = paired;
  return (
    <Card size="sm" data-slot="scan-photo">
      <CardContent className="flex items-center gap-3">
        {previewUrl && (
          <img
            src={previewUrl}
            alt={`Your scorecard, ${number} of 2`}
            className="aspect-4/3 w-photo-thumb shrink-0 rounded-lg bg-muted object-cover"
          />
        )}
        <PairedPhotoRow
          paired={paired}
          replace={
            <PhotoSourceSheet
              title={`Replace photo ${number}`}
              trigger={<Button variant={replaceVariant(paired)} size="sm" aria-label={`Replace photo ${number}`} />}
              onFile={onPick}
              pickNative={pickNative}
              accept={ACCEPT}
            >
              Replace
            </PhotoSourceSheet>
          }
        />
      </CardContent>
    </Card>
  );
}

interface SinglePhotoProps {
  step: PhotoStep;
  photo: File;
  previewUrl: string | null;
}

function SinglePhotoWide({ step, photo, previewUrl }: SinglePhotoProps) {
  return (
    <div data-slot="scan-photo" className="flex flex-col gap-3">
      {previewUrl && (
        <img
          src={previewUrl}
          alt="Your scorecard"
          className="aspect-4/3 w-card-photo rounded-photo bg-muted object-cover"
        />
      )}
      <span className="min-w-0 truncate text-body-sm text-muted-foreground">
        {photo.name} · {formatFileSize(photo.size)}
      </span>
      {!step.error && (
        <FileButton variant="secondary" accept={ACCEPT} onFile={step.pickPhoto}>
          {ANOTHER_PHOTO}
          <ArrowRight data-icon="inline-end" />
        </FileButton>
      )}
      <FileButton variant="outline" accept={ACCEPT} onFile={step.pickSecondPhoto}>
        <Plus data-icon="inline-start" />
        {ADD_OTHER_SIDE}
      </FileButton>
    </div>
  );
}

function SinglePhotoPhone({
  step,
  photo,
  previewUrl,
  pickNative,
}: SinglePhotoProps & { pickNative?: PickNative }) {
  return (
    <>
      <Card size="sm" data-slot="scan-photo">
        <CardContent className="flex items-center gap-3">
          {previewUrl && (
            <img
              src={previewUrl}
              alt="Your scorecard"
              className="aspect-4/3 w-photo-thumb shrink-0 rounded-lg bg-muted object-cover"
            />
          )}
          <span className="min-w-0 flex-1 truncate text-body font-semibold text-foreground">{photo.name}</span>
          {!step.error && (
            <PhotoSourceSheet
              title="Retake scorecard photo"
              trigger={<Button variant="secondary" />}
              onFile={step.pickPhoto}
              pickNative={pickNative}
              accept={ACCEPT}
            >
              Retake
            </PhotoSourceSheet>
          )}
        </CardContent>
      </Card>
      <PhotoSourceSheet
        title={ADD_OTHER_SIDE}
        trigger={<Button variant="outline" />}
        onFile={step.pickSecondPhoto}
        pickNative={pickNative}
        accept={ACCEPT}
      >
        <Plus data-icon="inline-start" />
        {ADD_OTHER_SIDE}
      </PhotoSourceSheet>
    </>
  );
}

export function ScanPhotoStepWide(props: ScanPhotoStepProps) {
  const { step, previewUrl } = props;
  const { photo } = step;
  const pair = pairedPhotos(props);

  if (!photo) {
    return (
      <Card data-slot="scan-upload">
        <CardContent className="flex flex-col gap-4">
          <Dropzone
            title="Drop a photo of your card"
            hint="JPG, PNG, HEIC or PDF"
            actionLabel="Choose photo"
            accept={ACCEPT}
            onFile={step.pickPhoto}
            className="min-h-dropzone"
          />
          <div className="flex flex-col gap-2 border-t border-border pt-4">
            <p className="text-body text-muted-foreground">Optional: pick the course.</p>
            <PresetCourseField course={step} />
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      <ScanFailed step={step} />
      <Card data-slot="scan-upload">
        <CardContent className="grid grid-cols-scan-photo gap-6">
          {pair.length > 0 ? (
            <div className="flex flex-col gap-5">
              {pair.map((paired) => (
                <PairedPhotoWide key={paired.number} paired={paired} />
              ))}
            </div>
          ) : (
            <SinglePhotoWide step={step} photo={photo} previewUrl={previewUrl} />
          )}
          <div className="flex flex-col gap-5">
            <ScanCardForm form={step} />
            {step.error && pair.length === 0 ? (
              <div className="grid grid-cols-2 gap-2.5">
                <FileButton size="lg" accept={ACCEPT} onFile={step.pickPhoto}>
                  {ANOTHER_PHOTO}
                </FileButton>
                <Button size="lg" variant="outline" onClick={step.extract}>
                  {READ_AGAIN}
                </Button>
              </div>
            ) : (
              <Button size="lg" variant={readVariant(step)} onClick={step.extract}>
                {readLabel(step)}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>
    </>
  );
}

export function ScanPhotoStepPhone({ pickNative, ...props }: ScanPhotoStepProps & { pickNative?: PickNative }) {
  const { step, previewUrl } = props;
  const { photo } = step;
  const pair = pairedPhotos(props);

  return (
    <>
      <ScanFailed step={step} />
      {pair.map((paired) => (
        <PairedPhotoPhone key={paired.number} paired={paired} pickNative={pickNative} />
      ))}
      {photo && pair.length === 0 && (
        <SinglePhotoPhone step={step} photo={photo} previewUrl={previewUrl} pickNative={pickNative} />
      )}
      <Card>
        <CardContent>
          <ScanCardForm form={step} />
        </CardContent>
      </Card>
      {photo && step.error && pair.length === 0 ? (
        <div className="flex flex-col gap-2">
          <PhotoSourceSheet
            title="Retake scorecard photo"
            trigger={<Button size="lg" />}
            onFile={step.pickPhoto}
            pickNative={pickNative}
            accept={ACCEPT}
          >
            {ANOTHER_PHOTO}
          </PhotoSourceSheet>
          <Button size="lg" variant="outline" onClick={step.extract}>
            {READ_AGAIN}
          </Button>
        </div>
      ) : (
        <ActionBar>
          {photo ? (
            <Button size="lg" variant={readVariant(step)} className="flex-1" onClick={step.extract}>
              {readLabel(step)}
            </Button>
          ) : (
            <PhotoSourceSheet
              title="Add scorecard photo"
              trigger={<Button size="lg" className="flex-1" />}
              onFile={step.pickPhoto}
              pickNative={pickNative}
              accept={ACCEPT}
            >
              <Camera data-icon="inline-start" />
              Add scorecard photo
            </PhotoSourceSheet>
          )}
        </ActionBar>
      )}
    </>
  );
}
