import { useParams, useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { useLeaveGuard } from "@/app/useLeaveGuard";
import { useShareRound } from "@/platform/useShareRound";
import { roundShareMessage } from "@/domain/share";
import { courseLabel } from "@/domain/course";
import { cn } from "@/brand/cn";
import {
  Alert,
  AlertDescription,
  AlertRetry,
  Button,
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardTitle,
  ConfirmDialog,
  CourseLinkSearch,
  Input,
  LoadingState,
  PageTitle,
  RoundFlowChart,
  RoundFlowFigures,
  RoundScorecard,
  RoundShareCard,
  StatValue,
  TeePicker,
  ToParPill,
} from "@/brand";
import { LinkCoursePanel } from "../components/LinkCoursePanel";
import { RoundComparisonSection } from "./components/RoundComparisonSection";
import { RoundSummaryCard } from "./components/RoundSummaryCard";
import { BackToRounds, RoundActions } from "./RoundActions";
import { useRoundDetailPageViewModel } from "./useRoundDetailPageViewModel";
import { RoundHandicapCard } from "./components/RoundHandicapCard";
import { HolePicker } from "@/brand";

export function RoundDetailPage({ userId }: { userId: string }) {
  const { roundId } = useParams<{ roundId: string }>();
  const navigate = useNavigate();
  const viewModel = useRoundDetailPageViewModel(userId, roundId);
  const { cardRef: shareCardRef, share: shareRound, sharing } = useShareRound();
  const guard = useLeaveGuard(viewModel.editor.dirty);

  if (viewModel.loading) {
    return <LoadingState>Loading round...</LoadingState>;
  }
  if (viewModel.loadError || !viewModel.played) {
    return (
      <div data-slot="round-load-error" className="flex flex-col gap-3.5 pb-6 md:gap-4">
        <div className="flex">
          <BackToRounds onClick={() => void navigate("/rounds")} />
        </div>
        <PageTitle size="heading">Round</PageTitle>
        <Alert tone="danger">
          <AlertDescription>{viewModel.loadError ?? "Could not load this round."}</AlertDescription>
          {viewModel.canRetryLoad && (
            <AlertRetry onClick={viewModel.retryLoad} disabled={viewModel.retryingLoad}>
              {viewModel.retryingLoad ? "Retrying…" : "Retry"}
            </AlertRetry>
          )}
        </Alert>
      </div>
    );
  }

  const played = viewModel.played;
  const editor = viewModel.editor;

  return (
    <div className="flex flex-col gap-3.5 pb-6 md:gap-4">
      <div aria-hidden className="pointer-events-none fixed top-0 left-full">
        <RoundShareCard ref={shareCardRef} round={played} />
      </div>

      <RoundActions
        editMode={editor.editing}
        saving={editor.saving}
        confirmDelete={viewModel.confirmDelete}
        deleting={viewModel.deleting}
        sharing={sharing}
        deleteLine={viewModel.deleteLine}
        canLink={viewModel.canLink}
        onEdit={viewModel.enterEditMode}
        onSave={() => editor.save()}
        onCancelEdit={editor.cancel}
        onShare={() => void shareRound(roundShareMessage(played))}
        onLink={viewModel.openLinkCourse}
        onDelete={viewModel.requestDelete}
        onConfirmDelete={() => viewModel.confirmDeleteRound(() => void navigate("/rounds"))}
        onCancelDelete={viewModel.cancelDelete}
        onBack={() => guard.request(-1)}
      />

      {viewModel.actionError && !guard.blocked && (
        <Alert tone="danger">
          <AlertDescription>{viewModel.actionError}</AlertDescription>
        </Alert>
      )}

      <div data-slot="round-title" className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 md:gap-x-6">
        {viewModel.dateLine && (
          <div className="col-span-2 text-body text-muted-foreground md:col-span-1">{viewModel.dateLine}</div>
        )}
        <PageTitle size="heading" className="col-start-1 mt-0.5 line-clamp-2 break-words">
          {courseLabel(played.course?.name)}
        </PageTitle>
        {viewModel.handicapAfter && (
          <RoundHandicapCard
            effect={viewModel.handicapAfter}
            className={cn(
              "col-start-2 mt-1 self-start md:mt-0 md:self-end",
              viewModel.dateLine && "row-start-2 md:row-span-2 md:row-start-1",
              editor.editing && "max-md:hidden",
            )}
          />
        )}
      </div>

      {viewModel.showLinkCourse && (
        <div className="max-w-130">
          <LinkCoursePanel
            userId={userId}
            roundId={played.id}
            title="Link to a course"
            onClose={viewModel.closeLinkCourse}
            onLinked={viewModel.closeLinkCourse}
          />
        </div>
      )}

      {editor.editing && (
        <div className="flex flex-col gap-3">
          <div className="max-w-130">
            <CourseLinkSearch
              query={editor.courseQuery}
              results={editor.courseResults}
              searching={editor.courseSearching}
              onQueryChange={editor.searchCourses}
              onSelectCourse={(c) => {
                void editor.pickCourse(c);
              }}
              onClose={editor.closeCourseSearch}
              reviewVariant
              onUseCustomName={editor.setCustomName}
              linkedName={editor.linkedName}
              customName={editor.customName}
              onClear={editor.changeCourse}
              clearLabel="Change course"
              focusOnOpen
            />
            {editor.playedNameToKeep && (
              <Button variant="linkMuted" className="mt-1.5" onClick={editor.keepPlayedName}>
                Keep "{editor.playedNameToKeep}" without linking
                <ArrowRight aria-hidden />
              </Button>
            )}
          </div>
          {viewModel.teeOptions.length > 0 ? (
            <TeePicker tees={viewModel.teeOptions} value={editor.teeBox} onChange={editor.setTeeBox} />
          ) : (
            <div className="flex items-center gap-2">
              <span aria-hidden className="text-body font-semibold text-foreground-secondary">
                Tee
              </span>
              <Input
                size="inline"
                aria-label="Tee"
                autoComplete="off"
                placeholder="e.g. White"
                value={editor.teeBox}
                onChange={(e) => editor.setTeeBox(e.target.value)}
                className="w-28"
              />
            </div>
          )}
        </div>
      )}

      <RoundSummaryCard round={played} className={editor.editing ? "max-md:hidden" : undefined} />

      {editor.editing && (
        <div data-slot="round-edit-score" className="flex items-center justify-between gap-3 md:hidden">
          <p className="text-body-lg text-foreground-secondary">Tap a hole to change it</p>
          <span className="inline-flex items-center gap-2">
            <StatValue size="md" className="font-bold">{played.score ?? "—"}</StatValue>
            <ToParPill toPar={played.toPar} size="md" className="font-bold" />
          </span>
        </div>
      )}

      <RoundScorecard
        round={played}
        teeBox={editor.activeTeeBox}
        pick={editor.editing ? { onPick: editor.openHole } : undefined}
        edits={
          editor.editing
            ? {
                onStrokesChange: (hole, strokes) => editor.setScore(hole, "strokes", strokes),
                onPuttsChange: (hole, putts) => editor.setScore(hole, "putts", putts),
                onGirChange: editor.setGir,
              }
            : undefined
        }
      />

      <HolePicker
        open={editor.pickerOpen}
        hole={viewModel.pickedHole}
        previousHole={editor.previousHole}
        nextHole={editor.nextHole}
        onClose={editor.closeHole}
        onStep={editor.stepHole}
        onPickStrokes={editor.pickStrokes}
        onTypeStrokes={editor.typeStrokes}
        onPickPutts={editor.pickPutts}
        onTypePutts={editor.typePutts}
        onGirChange={editor.setPickedGir}
      />

      {!editor.editing && (
        <div className="grid grid-cols-1 gap-3.5 md:grid-cols-round-detail md:gap-4">
          {viewModel.showFlow && (
            <Card data-slot="round-flow" size="lg">
              <CardHeader>
                <CardTitle level={2} className="text-body-lg font-semibold">
                  Round flow
                </CardTitle>
                <CardAction>
                  <RoundFlowFigures round={played} />
                </CardAction>
              </CardHeader>
              <CardContent>
                <RoundFlowChart round={played} />
              </CardContent>
            </Card>
          )}
          <RoundComparisonSection userId={userId} roundId={played.id} />
        </div>
      )}

      <ConfirmDialog
        open={guard.blocked}
        onOpenChange={(open) => {
          if (!open) guard.stay();
        }}
        title="Save changes before leaving?"
        tone="default"
        confirmLabel={editor.saving ? "Saving…" : "Save"}
        pending={editor.saving}
        onConfirm={() => editor.save(guard.leave)}
        alternative={{
          label: "Discard",
          onClick: () => {
            editor.cancel();
            guard.leave();
          },
        }}
        cancelLabel="Keep editing"
        error={editor.error}
      />
    </div>
  );
}
