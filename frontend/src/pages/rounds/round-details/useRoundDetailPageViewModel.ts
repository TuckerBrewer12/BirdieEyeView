import { useState, useMemo, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { isMissingOrForbidden, messageFrom } from "@/lib/userFacingErrors";
import { Round, roundLine, type HandicapAfterRound, type HoleScore } from "@/domain/round";
import { formatTeeName, getTee, teeOptions, teeRatingLabel, type TeeChoice } from "@/domain/course";
import { formatWeekday } from "@/domain/date";
import { roundsRepository, type RoundsRepository } from "../roundsRepository";
import { roundQuery } from "../roundsQueries";
import { useDeleteRound } from "../useDeleteRound";
import { useRoundEditorViewModel, type RoundEditorViewModel } from "./useRoundEditorViewModel";

export const ROUND_UNAVAILABLE = "We couldn't find this round.";

export interface RoundDetailUiState {
  loading: boolean;
  loadError: string | null;
  canRetryLoad: boolean;
  retryingLoad: boolean;
  played: Round | null;
  dateLine: string | null;
  handicapAfter: HandicapAfterRound | null;
  pickedHole: HoleScore | null;
  deleteLine: string;
  teeOptions: TeeChoice[];
  editor: RoundEditorViewModel;
  confirmDelete: boolean;
  deleting: boolean;
  actionError: string | null;
  showLinkCourse: boolean;
  canLink: boolean;
  showFlow: boolean;
}

export interface RoundDetailPageViewModel extends RoundDetailUiState {
  retryLoad: () => void;
  enterEditMode: () => void;
  requestDelete: () => void;
  confirmDeleteRound: (onDeleted: () => void) => void;
  cancelDelete: () => void;
  openLinkCourse: () => void;
  closeLinkCourse: () => void;
}

export function useRoundDetailPageViewModel(
  userId: string,
  roundId: string | undefined,
  repository: RoundsRepository = roundsRepository,
): RoundDetailPageViewModel {
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [showLinkCourse, setShowLinkCourse] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);
  const { mutate: deleteRound, isPending: deleting, error: deleteError, reset: resetDelete } =
    useDeleteRound(userId, repository);

  const {
    data: round,
    isLoading,
    isError,
    error: roundError,
    refetch,
  } = useQuery(roundQuery(roundId, repository));
  const unavailable = !roundId || (isError && isMissingOrForbidden(roundError));
  const failedError = isError ? messageFrom(roundError, "Could not load this round.") : null;
  const loadError = retryError ?? (unavailable ? ROUND_UNAVAILABLE : failedError);

  const retryLoad = useCallback(() => {
    if (!failedError) return;
    setRetryError(failedError);
    void refetch().finally(() => setRetryError(null));
  }, [failedError, refetch]);

  const editor = useRoundEditorViewModel(userId, round, repository);
  const { start: startEditing } = editor;

  const enterEditMode = useCallback(() => {
    setShowLinkCourse(false);
    setConfirmDelete(false);
    resetDelete();
    startEditing();
  }, [resetDelete, startEditing]);

  const confirmDeleteRound = useCallback((onDeleted: () => void) => {
    if (!roundId) return;
    deleteRound(roundId, { onSuccess: onDeleted });
  }, [roundId, deleteRound]);

  const played = useMemo(() => {
    if (!round) return null;
    return editor.editing ? Round.previewEdits(round, editor.scores, editor.activeCourse, editor.activeTeeBox) : round;
  }, [round, editor.editing, editor.scores, editor.activeCourse, editor.activeTeeBox]);
  const tee = getTee(editor.activeCourse, editor.activeTeeBox);

  return {
    loading: isLoading && retryError === null,
    loadError,
    canRetryLoad: retryError !== null || (isError && !unavailable),
    retryingLoad: retryError !== null,
    played,
    dateLine:
      [formatWeekday(played?.date), played?.teeBox ? formatTeeName(played.teeBox) : null, teeRatingLabel(tee)]
        .filter(Boolean)
        .join(" · ") || null,
    handicapAfter: editor.editing ? null : round?.handicapAfter ?? null,
    pickedHole: played?.holes.find((hole) => hole.hole === editor.pickedHole) ?? null,
    deleteLine: played ? roundLine(played) : "",
    teeOptions: teeOptions(editor.activeCourse),
    editor,
    confirmDelete,
    deleting,
    actionError:
      editor.error ?? (deleteError ? messageFrom(deleteError, "Could not delete this round.") : null),
    showLinkCourse,
    canLink: !!round && !editor.editing && !round.linkedCourse,
    showFlow: (played?.holes.filter((hole) => hole.runningToPar != null).length ?? 0) >= 3,
    retryLoad,
    enterEditMode,
    requestDelete: () => setConfirmDelete(true),
    confirmDeleteRound,
    cancelDelete: () => setConfirmDelete(false),
    openLinkCourse: () => setShowLinkCourse(true),
    closeLinkCourse: () => setShowLinkCourse(false),
  };
}
