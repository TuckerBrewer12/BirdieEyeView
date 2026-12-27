import {
  ONLY_SCORE,
  Round,
  holeFiguresAfter,
  isoDay,
  playedNineOf,
  courseHoleCount,
  renumberedScan,
  rowsRecordedIn,
  scanHoleCount,
  scanOnNine,
  scansOneNine,
  shiftedHoles,
  type CardRow,
  type CourseHoleCount,
  type HoleEdits,
  type PlayedNine,
  type RoundFormat,
  type TeeChoice,
} from "@/domain";
import { FRONT_HOLES, type CourseSummary } from "@/domain/course";
import type {
  CourseDto,
  SaveScanRequestDto,
  ScanDto,
  ScannedHoleScoreDto,
  ScannedTeeDto,
} from "@/types/api";

export type ScanMode = "scan" | "manual";

export type ScanStep = "upload" | "processing" | "player" | "setup" | "review" | "success";

export interface PickedCourse {
  id: string | null;
  name: string;
}

export interface ManualSetup {
  course: PickedCourse | null;
  teeBox: string;
  date: string;
  holes: RoundFormat;
}

export type ReviewCourse =
  | { status: "linked"; id: string | null; externalId: string | null; name: string; holeCount: number | null }
  | { status: "named"; name: string }
  | { status: "picking"; name: string | null };

export interface ScanReviewDraft {
  scan: ScanDto;
  holes: HoleEdits;
  date: string;
  teeBox: string | null;
  course: ReviewCourse;
  nine: PlayedNine | null;
  recorded: readonly CardRow[] | null;
  courseHoles: CourseHoleCount;
  cardHoles: CourseHoleCount | null;
}

export function todayIso(now: Date = new Date()): string {
  return isoDay(now);
}

export function scannedTeeOptions(course: ScanDto["round"]["course"] | null | undefined): TeeChoice[] {
  const options: TeeChoice[] = [];
  for (const tee of course?.tees ?? []) {
    if (tee.color) options.push({ name: tee.color, yards: null });
  }
  return options;
}

export function courseQueryFrom(name: string | null | undefined): string {
  return (name ?? "").trim().replace(/\s+/g, " ");
}

export function reviewFromScan(
  result: ScanDto,
  today: string,
  format: RoundFormat = 18,
  recorded: readonly CardRow[] = rowsRecordedIn(result),
  coursePickedFirst = false,
): ScanReviewDraft {
  const { round } = result;
  const nine = playedNineOf(format, round.hole_scores.map((score) => score.hole_number));
  const onlyTee = round.course?.tees?.length === 1 ? round.course.tees[0].color : null;
  return {
    scan: result,
    holes: {},
    date: round.date ? round.date.substring(0, 10) : today,
    teeBox: round.tee_box ?? onlyTee ?? null,
    course: { status: "picking", name: round.course?.name ?? null },
    nine,
    recorded,
    courseHoles: 18,
    cardHoles: coursePickedFirst ? null : courseHoleCount(round.course?.total_holes),
  };
}

export function reviewFromSetup(setup: ManualSetup, course: CourseDto | null): ScanReviewDraft {
  const nine = playedNineOf(setup.holes);
  const holeCount = courseHoleCount(course?.total_holes);
  const known = new Map((course?.holes ?? []).map((hole, i) => [hole.number ?? i + 1, hole]));
  const numbers = holeCount
    ? Array.from({ length: holeCount }, (_, i) => i + 1)
    : known.size > 0
      ? [...known.keys()]
      : Array.from({ length: 18 }, (_, i) => i + 1);
  const layout = numbers.map((number) => ({
    number,
    par: known.get(number)?.par ?? null,
    handicap: known.get(number)?.handicap ?? null,
  }));
  const holes = nine ? layout.filter((hole) => FRONT_HOLES.some((front) => front === hole.number)) : layout;
  const tees: ScannedTeeDto[] = (course?.tees ?? []).map((tee) => ({
    color: tee.color,
    slope_rating: tee.slope_rating,
    course_rating: tee.course_rating,
    hole_yardages: { ...tee.hole_yardages },
    course_handicap: tee.course_handicap,
  }));
  const blankScores: ScannedHoleScoreDto[] = holes.map((hole) => ({
    hole_number: hole.number,
    strokes: null,
    putts: null,
    shots_to_green: null,
    fairway_hit: null,
    green_in_regulation: null,
    calculated: [],
  }));

  const scan: ScanDto = {
    round: {
      course: setup.course
        ? {
            name: setup.course.name,
            location: course?.location ?? null,
            par: course?.par ?? null,
            total_holes: holeCount,
            holes,
            tees,
          }
        : null,
      tee_box: setup.teeBox || null,
      date: setup.date,
      hole_scores: blankScores,
      notes: null,
    },
    confidence: { overall: 1, level: "high", hole_scores: [] },
    fields_needing_review: [],
    review_notes: [],
  };

  const picked = setup.course;
  return {
    scan,
    holes: {},
    date: setup.date,
    teeBox: setup.teeBox || null,
    course: picked?.id
      ? { status: "linked", id: picked.id, externalId: null, name: picked.name, holeCount }
      : picked
        ? { status: "named", name: picked.name }
        : { status: "picking", name: null },
    nine,
    recorded: null,
    courseHoles: 18,
    cardHoles: null,
  };
}

export function withNine(draft: ScanReviewDraft, nine: PlayedNine): ScanReviewDraft {
  if (draft.nine === nine) return draft;
  const holes = scansOneNine(draft.scan) ? shiftedHoles(draft.holes, nine === "back" ? 9 : -9) : draft.holes;
  return { ...draft, nine, holes };
}

function atNewCourse(draft: ScanReviewDraft): boolean {
  const { course } = draft;
  const saved = course.status === "linked" && (course.id !== null || courseHoleCount(course.holeCount) !== null);
  return draft.nine === "front" && !saved;
}

export function asksCourseHoles(draft: ScanReviewDraft): boolean {
  return atNewCourse(draft) && draft.cardHoles !== 18;
}

export function withCourseHoles(draft: ScanReviewDraft, courseHoles: CourseHoleCount): ScanReviewDraft {
  return { ...draft, courseHoles };
}

function courseTotalHoles(draft: ScanReviewDraft): Partial<Pick<SaveScanRequestDto, "course_total_holes">> {
  if (!atNewCourse(draft)) return {};
  if (draft.cardHoles === 18) return { course_total_holes: 18 };
  return draft.courseHoles === 9 ? { course_total_holes: 9 } : {};
}

export function reviewedScan(draft: ScanReviewDraft): ScanDto {
  const picked = draft.course.status === "linked" ? draft.course.holeCount : null;
  return scanOnNine(draft.scan, draft.nine, scanHoleCount(draft.scan, picked));
}

export function onNineHoleLayout(draft: ScanReviewDraft): ScanReviewDraft {
  if (draft.nine !== "back") return draft;
  const holes = Object.entries(draft.holes)
    .filter(([hole]) => Number(hole) >= 10)
    .map(([hole, edit]) => [Number(hole) - 9, edit]);
  return { ...draft, scan: renumberedScan(reviewedScan(draft), -9), holes: Object.fromEntries(holes), nine: "front" };
}

export function withHoleEdit(draft: ScanReviewDraft, hole: number, edit: HoleEdits[number]): ScanReviewDraft {
  return { ...draft, holes: { ...draft.holes, [hole]: { ...draft.holes[hole], ...edit } } };
}

export function reviewCourseFrom(course: CourseSummary): { course: ReviewCourse } | { error: string } {
  const external = course.source === "external" || course.id.startsWith("external:");
  if (external && !course.externalId) {
    return {
      error: "External course result is missing provider ID. Please choose another match or enter a custom name.",
    };
  }
  return {
    course: {
      status: "linked",
      id: external ? null : course.id,
      externalId: course.externalId,
      name: course.name ?? course.id,
      holeCount: course.holeCount,
    },
  };
}

const recordedRows = (draft: ScanReviewDraft): readonly CardRow[] => draft.recorded ?? ONLY_SCORE;

function withFiguresWorkedOutAgain(scan: ScanDto, draft: ScanReviewDraft): ScanDto {
  const hole_scores = scan.round.hole_scores.map((score) => ({
    ...score,
    ...holeFiguresAfter(score, draft.holes[score.hole_number], recordedRows(draft)),
  }));
  return { ...scan, round: { ...scan.round, hole_scores } };
}

export function reviewedRound(draft: ScanReviewDraft, linkedCourse: CourseDto | null): Round {
  const { holes, teeBox, course } = draft;
  const scan = withFiguresWorkedOutAgain(reviewedScan(draft), draft);
  const asRead = Round.fromScan({ ...scan.round, tee_box: teeBox }, draft.nine ?? nineOfCourse(linkedCourse));
  const played = Round.previewEdits(asRead, holes, linkedCourse, teeBox);
  return {
    ...played,
    date: draft.date,
    teeBox,
    course: {
      id: linkedCourse?.id ?? null,
      name: course.name,
      location: linkedCourse?.location ?? scan.round.course?.location ?? null,
      par: played.par,
    },
  };
}

function nineOfCourse(course: CourseDto | null): PlayedNine | null {
  return course?.total_holes === 9 ? "front" : null;
}

export function saveRequestFrom(userId: string, draft: ScanReviewDraft): SaveScanRequestDto {
  const { course: picked, teeBox, holes } = draft;
  const scan = reviewedScan(draft);
  const course = scan.round.course;
  const courseName = picked.name ?? course?.name ?? null;

  const link: Partial<SaveScanRequestDto> =
    picked.status === "linked" && picked.id
      ? { course_id: picked.id, ...(picked.externalId ? { external_course_id: picked.externalId } : {}) }
      : picked.status === "linked" && picked.externalId
        ? { external_course_id: picked.externalId, course_name: courseName }
        : { course_name: courseName };

  const teeKey = teeBox?.toLowerCase();
  const tee = teeKey ? course?.tees?.find((t) => t.color?.toLowerCase() === teeKey) : undefined;
  const teeRatings: Partial<SaveScanRequestDto> = tee
    ? {
        tee_slope_rating: tee.slope_rating,
        tee_course_rating: tee.course_rating,
        tee_yardages: Object.keys(tee.hole_yardages).length > 0 ? tee.hole_yardages : undefined,
      }
    : {};

  return {
    user_id: userId,
    ...link,
    course_location: course?.location,
    tee_box: teeBox,
    ...teeRatings,
    ...(draft.nine ? { nine: draft.nine } : {}),
    ...courseTotalHoles(draft),
    date: draft.date,
    hole_scores: scan.round.hole_scores.map((score) => {
      const hole = score.hole_number;
      const edit = holes[hole];
      return {
        hole_number: hole,
        ...holeFiguresAfter(score, edit, recordedRows(draft)),
        fairway_hit: score.fairway_hit,
        green_in_regulation: edit?.gir !== undefined ? edit.gir : score.green_in_regulation,
      };
    }),
    course_holes: course?.holes.map((hole) => ({ hole_number: hole.number, par: hole.par, handicap: hole.handicap })),
    all_tees: course?.tees
      ?.filter((t) => t.color)
      .map((t) => ({
        color: t.color!,
        slope_rating: t.slope_rating,
        course_rating: t.course_rating,
        hole_yardages: t.hole_yardages ?? {},
      })),
  };
}
