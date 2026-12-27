import { useCallback, useEffect, useMemo, useState } from "react";
import { scanRepository, type ScanRepository } from "@/data/scanRepository";
import {
  holesToFill,
  notesWithGaps,
  strokesToCheck,
  teeOptions,
  type CourseHoleCount,
  type PlayedNine,
  type ReviewNote,
  type Round,
  type TeeChoice,
} from "@/domain";
import { useCourseSearch, type CourseSearch } from "@/data/useCourseSearch";
import { messageFrom, USER_FACING_ERRORS } from "@/lib/userFacingErrors";
import type { CourseSummary } from "@/domain/course";
import { coursesRepository, type CoursesRepository } from "../courses/coursesRepository";
import { useCourse } from "../courses/useCourse";
import {
  asksCourseHoles,
  reviewCourseFrom,
  reviewedRound,
  reviewedScan,
  saveRequestFrom,
  scannedTeeOptions,
  todayIso,
  withCourseHoles,
  withHoleEdit,
  onNineHoleLayout,
  withNine,
  type ScanReviewDraft,
} from "./scanModel";
import { newScanSession, useScanSession } from "./scanSession";
import { useSaveScan } from "./useSaveScan";

export interface ScanReviewRepositories {
  scan: ScanRepository;
  courses: CoursesRepository;
}

const defaultRepositories: ScanReviewRepositories = {
  scan: scanRepository,
  courses: coursesRepository,
};

export interface ScanReviewViewModel {
  round: Round | null;
  toCheck: number[];
  notes: ReviewNote[];
  setStrokes: (hole: number, strokes: number | null) => void;
  setPutts: (hole: number, putts: number | null) => void;
  recordsShots: boolean;
  setShots: (hole: number, shots: number | null) => void;
  setGir: (hole: number, gir: boolean | null) => void;

  courseSearch: CourseSearch;
  linkedName: string | undefined;
  customName: string | undefined;
  nameToKeep: string | null;
  courseMissing: boolean;
  courseInvalid: boolean;
  pickCourse: (course: CourseSummary) => void;
  nameCourse: (name: string) => void;
  changeCourse: () => void;

  nine: PlayedNine | null;
  setNine: (nine: PlayedNine) => void;
  asksCourseHoles: boolean;
  courseHoles: CourseHoleCount;
  setCourseHoles: (courseHoles: CourseHoleCount) => void;

  tees: TeeChoice[];
  teeBox: string;
  setTeeBox: (teeBox: string) => void;
  date: string;
  setDate: (date: string) => void;
  today: string;

  saving: boolean;
  canSave: boolean;
  error: string | null;
  save: () => void;
  reset: () => void;
}

export function useScanReviewViewModel(
  userId: string,
  repositories: ScanReviewRepositories = defaultRepositories,
): ScanReviewViewModel {
  const { scan, courses } = repositories;
  const { session, setSession } = useScanSession();
  const draft = session.review;
  const [linkError, setLinkError] = useState<string | null>(null);
  const [savedWithoutCourse, setSavedWithoutCourse] = useState(false);

  const externalSearch = useMemo(
    () => ({ searchCourses: (query: string, user?: string) => courses.searchCourses(query, user, true) }),
    [courses],
  );
  const courseSearch = useCourseSearch(userId, externalSearch);
  const { reset: resetSearch, setQuery: setSearchQuery } = courseSearch;
  const { mutateAsync: saveScan, isPending: saving, error: saveError, reset: resetSave } =
    useSaveScan(userId, scan);

  const linkedId = draft?.course.status === "linked" ? (draft.course.id ?? undefined) : undefined;
  const linkedQuery = useCourse(linkedId, courses);
  const linkedCourse = linkedId ? (linkedQuery.data ?? null) : null;

  const round = useMemo(() => (draft ? reviewedRound(draft, linkedCourse) : null), [draft, linkedCourse]);

  const update = useCallback(
    (change: (draft: ScanReviewDraft) => ScanReviewDraft) =>
      setSession((current) => (current.review ? { ...current, review: change(current.review) } : current)),
    [setSession],
  );

  const nineHoleCourse = linkedCourse?.total_holes === 9;
  const playedNine = draft?.nine ?? null;
  useEffect(() => {
    if (nineHoleCourse && playedNine === "back") update(onNineHoleLayout);
  }, [nineHoleCourse, playedNine, update]);
  const reviewed = draft && reviewedScan(draft);
  const gaps = reviewed && draft.recorded ? holesToFill(reviewed, draft.holes, draft.recorded) : [];
  const canSave = !saving && gaps.length === 0 && !(playedNine === "back" && (linkedQuery.isLoading || nineHoleCourse));

  const pickCourse = useCallback(
    (picked: CourseSummary) => {
      const link = reviewCourseFrom(picked);
      if ("error" in link) {
        setLinkError(link.error);
        return;
      }
      setLinkError(null);
      if (!saving) resetSave();
      update((current) => ({ ...current, course: link.course }));
      resetSearch();
    },
    [update, resetSearch, resetSave, saving],
  );

  const nameCourse = useCallback(
    (name: string) => {
      setLinkError(null);
      if (!saving) resetSave();
      update((current) => ({ ...current, course: { status: "named", name } }));
      resetSearch();
    },
    [update, resetSearch, resetSave, saving],
  );

  const changeCourse = useCallback(() => {
    const name = draft?.course.name ?? null;
    update((current) => ({ ...current, course: { status: "picking", name } }));
    setSearchQuery(name ?? "");
  }, [draft, update, setSearchQuery]);

  const save = useCallback(() => {
    if (!draft || !canSave) return;
    setLinkError(null);
    setSavedWithoutCourse(draft.course.status === "picking");
    saveScan(saveRequestFrom(userId, draft))
      .then((roundId) => setSession({ ...newScanSession(), savedRoundId: roundId }))
      .catch(() => undefined);
  }, [draft, canSave, saveScan, userId, setSession]);

  const reset = useCallback(() => {
    setLinkError(null);
    setSavedWithoutCourse(false);
    resetSearch();
    resetSave();
  }, [resetSearch, resetSave]);

  const course = draft?.course;
  const courseMissing = course?.status === "picking";
  const scannedCourse = draft?.scan.round.course ?? null;
  const teeBox = draft?.teeBox ?? "";

  return {
    round,
    toCheck: reviewed ? strokesToCheck(reviewed, draft.holes) : [],
    notes: reviewed ? notesWithGaps(reviewed, draft.holes, gaps) : [],
    setStrokes: (hole, strokes) => update((current) => withHoleEdit(current, hole, { strokes })),
    setPutts: (hole, putts) => update((current) => withHoleEdit(current, hole, { putts })),
    recordsShots: draft?.recorded?.includes("shots") ?? false,
    setShots: (hole, shots) => update((current) => withHoleEdit(current, hole, { shots })),
    setGir: (hole, gir) => update((current) => withHoleEdit(current, hole, { gir })),

    courseSearch,
    linkedName: course?.status === "linked" ? course.name : undefined,
    customName: course?.status === "named" ? course.name : undefined,
    nameToKeep: course?.status === "picking" && !courseSearch.query ? course.name : null,
    courseMissing,
    courseInvalid: savedWithoutCourse && courseMissing,
    pickCourse,
    nameCourse,
    changeCourse,

    nine: nineHoleCourse ? null : playedNine,
    setNine: (nine) => update((current) => withNine(current, nine)),
    asksCourseHoles: !!draft && asksCourseHoles(draft),
    courseHoles: draft?.courseHoles ?? 18,
    setCourseHoles: (courseHoles) => update((current) => withCourseHoles(current, courseHoles)),

    tees: linkedCourse ? teeOptions(linkedCourse) : scannedTeeOptions(scannedCourse),
    teeBox,
    setTeeBox: (next) => update((current) => ({ ...current, teeBox: next || null })),
    date: draft?.date ?? "",
    setDate: (date) => update((current) => ({ ...current, date })),
    today: todayIso(),

    saving,
    canSave,
    error: saveError ? messageFrom(saveError, USER_FACING_ERRORS.saveRound) : linkError,
    save,
    reset,
  };
}
