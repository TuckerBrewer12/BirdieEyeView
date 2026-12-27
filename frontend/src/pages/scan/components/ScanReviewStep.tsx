import { ArrowRight, Loader2 } from "lucide-react";
import {
  ActionBar,
  Alert,
  AlertDescription,
  AlertTitle,
  Button,
  Card,
  CardContent,
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
  CourseLinkSearch,
  Field,
  FieldDescription,
  FieldLabel,
  Input,
  PageTitle,
  PlayedNinePicker,
  RoundFormatPicker,
  RoundProgressTag,
  RoundScorecard,
} from "@/brand";
import { formatCourseName } from "@/domain/course";
import { pluralize } from "@/domain/format";
import { cardPhotos, holesToCheck, reviewReasons, ringedBelow, type CardPhoto } from "../present";
import { TeeField } from "./TeeField";
import type { ScanReviewViewModel } from "../useScanReviewViewModel";

interface ScanReviewStepProps {
  review: ScanReviewViewModel;
  title: string;
  manual: boolean;
  photoUrls: readonly (string | null)[];
  onStartOver: () => void;
}

export function ScanReviewStep({ review, title, manual, photoUrls, onStartOver }: ScanReviewStepProps) {
  const { round, toCheck } = review;
  if (!round) return null;
  const photos = manual ? [] : cardPhotos(photoUrls);
  const showPhoto = photos.length > 0;

  return (
    <div data-slot="scan-review" className="flex flex-col gap-4 md:gap-5">
      <div className="flex items-center justify-between gap-4">
        <PageTitle>{title}</PageTitle>
        <ActionBar>
          <Button variant="outline" size="lg" onClick={onStartOver}>
            Start over
          </Button>
          <Button size="lg" className="flex-1 md:flex-none" disabled={!review.canSave} onClick={review.save}>
            {review.saving && <Loader2 data-icon="inline-start" className="animate-spin" />}
            Save round
          </Button>
        </ActionBar>
      </div>

      {review.error && (
        <Alert tone="danger">
          <AlertDescription>{review.error}</AlertDescription>
        </Alert>
      )}

      <WhatToCheck toCheck={toCheck} notes={review.notes} />

      <div className={showPhoto ? "grid grid-cols-1 gap-4 md:grid-cols-scan-review" : "flex flex-col"}>
        {showPhoto && (
          <Card className="hidden md:flex">
            <CardContent className="flex flex-col gap-3">
              {photos.map(({ url, label }) => (
                <img
                  key={label}
                  src={url}
                  alt={label}
                  className="h-card-photo w-full rounded-photo bg-muted object-cover"
                />
              ))}
            </CardContent>
          </Card>
        )}

        <Card>
          <CardContent className="flex flex-col gap-4">
            {showPhoto && <PhotoRow photos={photos} />}
            <CourseField review={review} />
            <div className="grid grid-cols-2 items-start gap-3">
              <TeeField id="review-tee" tees={review.tees} teeBox={review.teeBox} setTeeBox={review.setTeeBox} />
              <Field>
                <FieldLabel htmlFor="review-date">Date</FieldLabel>
                <Input
                  id="review-date"
                  type="date"
                  value={review.date}
                  max={review.today}
                  onChange={(e) => review.setDate(e.target.value)}
                />
              </Field>
            </div>
            {review.nine && <PlayedNinePicker nine={review.nine} onChange={review.setNine} />}
            {review.asksCourseHoles && (
              <RoundFormatPicker
                label="Course holes"
                format={review.courseHoles}
                onChange={review.setCourseHoles}
              />
            )}
          </CardContent>
        </Card>
      </div>

      <RoundScorecard
        round={round}
        teeBox={review.teeBox || null}
        toCheck={toCheck}
        action={
          <>
            <RoundProgressTag round={round} />
            <span className="text-body-sm">Tap any score to edit</span>
          </>
        }
        edits={{
          onStrokesChange: review.setStrokes,
          onPuttsChange: review.setPutts,
          onShotsChange: review.recordsShots ? review.setShots : undefined,
          onGirChange: review.setGir,
        }}
      />
    </div>
  );
}

function WhatToCheck({ toCheck, notes }: Pick<ScanReviewViewModel, "toCheck" | "notes">) {
  if (toCheck.length === 0 && notes.length === 0) return null;
  const holes = holesToCheck(toCheck, notes);
  return (
    <Alert tone="warning" data-slot="scores-to-check">
      <AlertTitle>{holes > 0 ? `${pluralize(holes, "hole")} to check` : "Check these scores"}</AlertTitle>
      <AlertDescription className="flex flex-col gap-1.5">
        {notes.length > 0 && (
          <ul className="flex flex-col gap-1.5">
            {reviewReasons(notes).map(({ where, message }) => (
              <li key={message}>
                {where && <strong className="font-semibold">{where}:</strong>} {message}
              </li>
            ))}
          </ul>
        )}
        {toCheck.length > 0 && <p>{ringedBelow(toCheck)}</p>}
      </AlertDescription>
    </Alert>
  );
}

function PhotoRow({ photos }: { photos: readonly CardPhoto[] }) {
  return (
    <Collapsible className="flex flex-col gap-3 border-b border-border pb-4 md:hidden">
      <div className="flex items-center gap-3">
        <img
          src={photos[0].url}
          alt=""
          className="aspect-4/3 w-photo-thumb shrink-0 rounded-lg bg-muted object-cover"
        />
        <span className="flex-1 text-body font-semibold text-foreground">Your card</span>
        <CollapsibleTrigger render={<Button variant="ghost" />}>View</CollapsibleTrigger>
      </div>
      <CollapsibleContent className="flex flex-col gap-3">
        {photos.map(({ url, label }) => (
          <img key={label} src={url} alt={label} className="w-full rounded-photo object-contain" />
        ))}
      </CollapsibleContent>
    </Collapsible>
  );
}

function CourseField({ review }: { review: ScanReviewViewModel }) {
  const { courseSearch, nameToKeep } = review;
  return (
    <Field>
      <FieldLabel htmlFor="review-course">Course</FieldLabel>
      <CourseLinkSearch
        inputId="review-course"
        surface="plain"
        query={courseSearch.query}
        results={courseSearch.results}
        searching={courseSearch.searching}
        onQueryChange={courseSearch.setQuery}
        onSelectCourse={review.pickCourse}
        onClose={courseSearch.reset}
        reviewVariant
        onUseCustomName={review.nameCourse}
        linkedName={review.linkedName ? formatCourseName(review.linkedName) : undefined}
        customName={review.customName ? formatCourseName(review.customName) : undefined}
        onClear={review.changeCourse}
        clearLabel="Change course"
        invalid={review.courseInvalid}
        describedBy={review.courseMissing ? "review-course-hint" : undefined}
      />
      {review.courseMissing && (
        <FieldDescription id="review-course-hint">Link a course or type its name to save</FieldDescription>
      )}
      {nameToKeep && (
        <Button
          variant="linkMuted"
          className="self-start"
          onClick={() => review.nameCourse(nameToKeep)}
        >
          Save as "{formatCourseName(nameToKeep)}" without linking
          <ArrowRight aria-hidden />
        </Button>
      )}
    </Field>
  );
}
