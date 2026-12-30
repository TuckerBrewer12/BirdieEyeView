import { useCallback, useMemo, useReducer, useState } from "react";
import { useCourseSearch } from "@/data/useCourseSearch";
import { messageFrom } from "@/lib/userFacingErrors";
import { Round, type CourseEdit, type HoleEdits, type RoundDetail } from "@/domain";
import type { CourseSummary } from "@/domain/course";
import type { CourseDto } from "@/types/api";
import { roundsRepository, type RoundsRepository } from "../roundsRepository";
import { useSaveRound } from "../useSaveRound";
import { closedEditor, editorChanged, neighbourHole, roundEditor, toggled } from "./roundEditorModel";

const NO_EDITS: HoleEdits = {};
const PICKING: CourseEdit = { status: "picking" };

interface HolePickerState {
  open: boolean;
  hole: number | null;
}

const PICKER_CLOSED: HolePickerState = { open: false, hole: null };

export interface RoundEditorViewModel {
  editing: boolean;
  dirty: boolean;
  saving: boolean;
  error: string | null;
  scores: HoleEdits;
  teeBox: string;
  course: CourseEdit;
  activeCourse: CourseDto | null;
  activeTeeBox: string | null;
  linkedName: string | undefined;
  customName: string | undefined;
  playedNameToKeep: string | null;
  courseQuery: string;
  courseResults: CourseSummary[];
  courseSearching: boolean;
  start: () => void;
  cancel: () => void;
  save: (onSaved?: () => void) => void;
  setScore: (hole: number, field: "strokes" | "putts", value: number | null) => void;
  setGir: (hole: number, value: boolean | null) => void;
  pickerOpen: boolean;
  pickedHole: number | null;
  previousHole: number | null;
  nextHole: number | null;
  openHole: (hole: number) => void;
  closeHole: () => void;
  stepHole: (step: 1 | -1) => void;
  pickStrokes: (strokes: number) => void;
  typeStrokes: (strokes: number | null) => void;
  pickPutts: (putts: number) => void;
  typePutts: (putts: number | null) => void;
  setPickedGir: (gir: boolean | null) => void;
  setTeeBox: (teeBox: string) => void;
  searchCourses: (query: string) => void;
  pickCourse: (course: CourseSummary) => Promise<void>;
  closeCourseSearch: () => void;
  setCustomName: (name: string) => void;
  keepPlayedName: () => void;
  changeCourse: () => void;
}

export function useRoundEditorViewModel(
  userId: string,
  round: RoundDetail | undefined,
  repository: RoundsRepository = roundsRepository,
): RoundEditorViewModel {
  const [editor, dispatch] = useReducer(roundEditor, closedEditor);
  const [courseLoadError, setCourseLoadError] = useState<string | null>(null);
  const [picker, setPicker] = useState<HolePickerState>(PICKER_CLOSED);
  const search = useCourseSearch(userId, repository);
  const { reset: resetSearch } = search;
  const { mutate: saveRound, isPending: saving, error: saveError, reset: resetSave } =
    useSaveRound(userId, repository);

  const clearErrors = useCallback(() => {
    resetSave();
    setCourseLoadError(null);
  }, [resetSave]);

  const start = useCallback(() => {
    if (!round) return;
    clearErrors();
    resetSearch();
    setPicker(PICKER_CLOSED);
    dispatch({ type: "start", round });
  }, [round, clearErrors, resetSearch]);

  const cancel = useCallback(() => {
    clearErrors();
    resetSearch();
    setPicker(PICKER_CLOSED);
    dispatch({ type: "stop" });
  }, [clearErrors, resetSearch]);

  const save = useCallback((onSaved?: () => void) => {
    if (!round || !editor.editing) return;
    clearErrors();
    const { holes, teeBox, course } = editor;
    saveRound(
      { round, edits: { holes, teeBox, course } },
      {
        onSuccess: () => {
          setPicker(PICKER_CLOSED);
          dispatch({ type: "stop" });
          onSaved?.();
        },
      },
    );
  }, [round, editor, clearErrors, saveRound]);

  const pickCourse = useCallback(async (course: CourseSummary) => {
    clearErrors();
    resetSearch();
    try {
      dispatch({ type: "linkCourse", course: await repository.getCourse(course.id) });
    } catch (err) {
      setCourseLoadError(messageFrom(err, "Could not load that course."));
    }
  }, [repository, clearErrors, resetSearch]);

  const course = editor.editing ? editor.course : PICKING;
  const activeCourse =
    editor.editing && editor.course.status === "linked" ? editor.course.course : round?.linkedCourse ?? null;
  const playedName = round?.playedName ?? null;
  const parOf = (hole: number) => (round ? Round.holePar(round, activeCourse, hole) : null);
  const holeNumbers = useMemo(() => round?.holes.map((hole) => hole.hole) ?? [], [round]);
  const picked = picker.hole;
  const pickedEdit = editor.editing && picked != null ? editor.holes[picked] : undefined;
  const setPicked = (field: "strokes" | "putts", value: number | null) => {
    if (picked != null) dispatch({ type: "setScore", hole: picked, field, value, par: parOf(picked) });
  };

  return {
    editing: editor.editing,
    dirty: editorChanged(editor, round),
    saving,
    error: saveError ? messageFrom(saveError, "Could not save this round.") : courseLoadError,
    scores: editor.editing ? editor.holes : NO_EDITS,
    teeBox: editor.editing ? editor.teeBox : "",
    course,
    activeCourse,
    activeTeeBox: editor.editing ? editor.teeBox : round?.teeBox ?? null,
    linkedName: course.status === "linked" ? course.course.name ?? undefined : undefined,
    customName: course.status === "custom" ? course.name : undefined,
    playedNameToKeep:
      editor.editing && course.status === "picking" && !search.query ? playedName : null,
    courseQuery: search.query,
    courseResults: search.results,
    courseSearching: search.searching,
    start,
    cancel,
    save,
    setScore: (hole, field, value) => dispatch({ type: "setScore", hole, field, value, par: parOf(hole) }),
    setGir: (hole, value) => dispatch({ type: "setGir", hole, value, par: parOf(hole) }),
    pickerOpen: editor.editing && picker.open,
    pickedHole: picked,
    previousHole: neighbourHole(holeNumbers, picked, -1),
    nextHole: neighbourHole(holeNumbers, picked, 1),
    openHole: (hole) => setPicker({ open: true, hole }),
    closeHole: () => setPicker((current) => ({ ...current, open: false })),
    stepHole: (step) => {
      const next = neighbourHole(holeNumbers, picked, step);
      if (next != null) setPicker({ open: true, hole: next });
    },
    pickStrokes: (strokes) => setPicked("strokes", toggled(pickedEdit?.strokes, strokes)),
    typeStrokes: (strokes) => setPicked("strokes", strokes),
    pickPutts: (putts) => setPicked("putts", toggled(pickedEdit?.putts, putts)),
    typePutts: (putts) => setPicked("putts", putts),
    setPickedGir: (gir) => {
      if (picked != null) dispatch({ type: "setGir", hole: picked, value: gir, par: parOf(picked) });
    },
    setTeeBox: (teeBox) => dispatch({ type: "setTeeBox", teeBox }),
    searchCourses: search.setQuery,
    pickCourse,
    closeCourseSearch: () => {
      if (round) dispatch({ type: "restoreCourse", round });
      resetSearch();
    },
    setCustomName: (name) => {
      dispatch({ type: "useCustomName", name });
      resetSearch();
    },
    keepPlayedName: () => {
      if (!playedName) return;
      dispatch({ type: "useCustomName", name: playedName });
      resetSearch();
    },
    changeCourse: () => {
      dispatch({ type: "changeCourse" });
      resetSearch();
    },
  };
}
