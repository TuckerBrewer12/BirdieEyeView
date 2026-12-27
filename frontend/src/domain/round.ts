import type {
  CourseDto,
  HoleScoreDto,
  HoleSummaryDto,
  NinesDto,
  RoundDto,
  RoundSummaryDto,
  ScannedRoundDto,
  ScoreCountsDto,
} from "@/types/api";
import { BACK_HOLES, FRONT_HOLES, formatCourseName, formatTeeName, getHole, getTee } from "./course";
import { formatDayShort } from "./date";
import { SCORE_KINDS, scoreKind, strokesToPar, type ScoreKind } from "./score";

export interface HoleSummary {
  hole: number;
  strokes: number | null;
  kind: ScoreKind | null;
  runningToPar: number | null;
}

export interface HoleScore extends HoleSummary {
  par: number | null;
  handicap: number | null;
  yardage: number | null;
  putts: number | null;
  gir: boolean | null;
  shotsToGreen: number | null;
  fairway: boolean | null;
  toPar: number | null;
  threePutt: boolean;
}

export interface WorstStretch {
  firstHole: number;
  lastHole: number;
  toPar: number;
}

export interface NineSummary {
  holes: HoleSummary[];
  total: number | null;
}

export interface Nine extends NineSummary {
  holes: HoleScore[];
  par: number | null;
  toPar: number | null;
  putts: number | null;
  gir: number | null;
  yards: number | null;
}

export interface RoundCourse {
  id: string | null;
  name: string | null;
  location: string | null;
  par: number | null;
}

export type ScoreCounts = ScoreCountsDto;

export type RoundFormat = 9 | 18;

export type PlayedNine = "front" | "back";

export interface RoundSummary {
  id: string;
  date: string | null;
  format: RoundFormat | null;
  holesPlayed: number | null;
  course: Pick<RoundCourse, "id" | "name"> | null;
  teeBox: string | null;
  holes: HoleSummary[];
  frontNine: NineSummary;
  backNine: NineSummary;
  score: number | null;
  toPar: number | null;
  putts: number | null;
  scoreCounts: ScoreCounts;
  bestRank: number | null;
  worstRank: number | null;
}

export interface Round extends RoundSummary {
  course: RoundCourse | null;
  holes: HoleScore[];
  frontNine: Nine;
  backNine: Nine;
  par: number | null;
  gir: number | null;
  yards: number | null;
  holesPlayed: number;
  courseHandicap: number | null;
  netScore: number | null;
  worstStretch: WorstStretch | null;
  playedNine: PlayedNine | null;
}

export type HoleEdits = Record<
  number,
  { strokes?: number | null; putts?: number | null; shots?: number | null; gir?: boolean | null }
>;

export interface RoundDetail extends Round {
  linkedCourse: CourseDto | null;
  playedName: string | null;
}

export type CourseEdit =
  | { status: "linked"; course: CourseDto }
  | { status: "custom"; name: string }
  | { status: "picking" };

export interface RoundEdits {
  holes: HoleEdits;
  teeBox: string;
  course: CourseEdit;
}

function holeScore(dto: HoleScoreDto): HoleScore {
  return {
    hole: dto.hole_number,
    par: dto.par,
    handicap: dto.handicap,
    yardage: dto.yardage,
    strokes: dto.strokes,
    putts: dto.putts,
    gir: dto.green_in_regulation,
    shotsToGreen: dto.shots_to_green,
    fairway: dto.fairway_hit,
    toPar: dto.to_par,
    kind: dto.kind,
    threePutt: dto.three_putt,
    runningToPar: dto.running_to_par,
  };
}

function nines(
  holes: HoleScore[],
  front: number | null,
  back: number | null,
  figures: NinesDto,
): Pick<Round, "frontNine" | "backNine"> {
  const nine = (onNine: HoleScore[], total: number | null, sent: NinesDto["front"]): Nine => ({
    holes: onNine,
    total,
    par: sent.par,
    toPar: sent.to_par,
    putts: sent.putts,
    gir: sent.gir,
    yards: sent.yards,
  });
  return {
    frontNine: nine(holes.filter((hole) => hole.hole <= 9), front, figures.front),
    backNine: nine(holes.filter((hole) => hole.hole >= 10), back, figures.back),
  };
}

function holeSummary(dto: HoleSummaryDto): HoleSummary {
  return { hole: dto.hole_number, strokes: dto.strokes, kind: dto.kind, runningToPar: dto.running_to_par };
}

function playedNineOf(intended: readonly number[] | null): PlayedNine | null {
  if (intended?.length !== 9) return null;
  return intended[0] >= 10 ? "back" : "front";
}

function formatOf(holes: number | null): RoundFormat | null {
  return holes === 9 || holes === 18 ? holes : null;
}

function formatOfIntended(intended: readonly number[] | null | undefined): RoundFormat | null {
  if (!intended) return null;
  return intended.length === 9 ? 9 : 18;
}

function fromSummary(dto: RoundSummaryDto): RoundSummary {
  const holes = dto.hole_scores.map(holeSummary);
  return {
    id: dto.id,
    date: dto.date,
    format: formatOf(dto.holes),
    holesPlayed: dto.holes_played ?? null,
    course: { id: dto.course_id, name: dto.course_name },
    teeBox: dto.tee_box,
    holes,
    frontNine: { holes: holes.filter((hole) => hole.hole <= 9), total: dto.front_nine },
    backNine: { holes: holes.filter((hole) => hole.hole >= 10), total: dto.back_nine },
    score: dto.total_score,
    toPar: dto.to_par,
    putts: dto.total_putts,
    scoreCounts: dto.score_counts,
    bestRank: dto.best_rank,
    worstRank: dto.worst_rank,
  };
}

function fromDto(dto: RoundDto): Round {
  const holes = dto.hole_scores.map(holeScore);
  const course = dto.course;
  return {
    id: dto.id ?? "",
    date: dto.date,
    course: {
      id: course?.id ?? null,
      name: dto.course_name_played ?? course?.name ?? null,
      location: course?.location ?? null,
      par: course?.par ?? null,
    },
    teeBox: dto.tee_box,
    holes,
    ...nines(holes, dto.front_nine, dto.back_nine, dto.nines),
    score: dto.total_score,
    par: dto.par,
    toPar: dto.to_par,
    putts: dto.total_putts,
    gir: dto.total_gir,
    yards: dto.yards,
    scoreCounts: dto.score_counts,
    holesPlayed: dto.holes_played,
    courseHandicap: dto.course_handicap,
    netScore: dto.net_score,
    format: formatOfIntended(dto.intended_holes),
    bestRank: null,
    worstRank: null,
    worstStretch: dto.worst_stretch && {
      firstHole: dto.worst_stretch.first_hole,
      lastHole: dto.worst_stretch.last_hole,
      toPar: dto.worst_stretch.to_par,
    },
    playedNine: playedNineOf(dto.intended_holes),
  };
}

function detailFromDto(dto: RoundDto): RoundDetail {
  return { ...fromDto(dto), linkedCourse: dto.course, playedName: dto.course_name_played };
}

function nineTotal(holes: HoleScore[]): number | null {
  if (holes.length !== 9 || holes.some((hole) => hole.strokes == null)) return null;
  return holes.reduce((sum, hole) => sum + hole.strokes!, 0);
}

function sumIfAll(values: (number | null | undefined)[]): number | null {
  if (values.length === 0 || values.some((value) => value == null)) return null;
  return values.reduce<number>((sum, value) => sum + value!, 0);
}

function puttsOf(holes: HoleScore[]): number | null {
  const scored = holes.filter((hole) => hole.strokes != null);
  if (scored.length === 0 || scored.some((hole) => hole.putts == null)) return null;
  return scored.reduce((sum, hole) => sum + hole.putts!, 0);
}

function girOf(holes: HoleScore[]): number | null {
  const recorded = holes.filter((hole) => hole.gir != null);
  return recorded.length > 0 ? recorded.filter((hole) => hole.gir).length : null;
}

type TeeDto = CourseDto["tees"][number];

function teeCourseHandicap(tee: TeeDto, nine: PlayedNine | null): number | null {
  if (nine === "front") return tee.front_nine_course_handicap;
  if (nine === "back") return tee.back_nine_course_handicap;
  return tee.course_handicap;
}

function previewEdits(round: Round, edits: HoleEdits, course?: CourseDto | null, teeBox?: string | null): Round {
  const tee = getTee(course, teeBox);
  const yardsCleared = !tee && !!course && course.id !== round.course?.id;
  const yardageOf = (hole: number, current: number | null) =>
    tee ? tee.hole_yardages[hole] ?? null : yardsCleared ? null : current;

  const holes = round.holes.map((hole) => {
    const edit = edits[hole.hole];
    const strokes = edit?.strokes !== undefined ? edit.strokes : hole.strokes;
    const putts = edit?.putts !== undefined ? edit.putts : hole.putts;
    const shotsToGreen = edit?.shots !== undefined ? edit.shots : hole.shotsToGreen;
    const gir = edit?.gir !== undefined ? edit.gir : hole.gir;
    const courseHole = getHole(course, hole.hole);
    const par = courseHole?.par ?? hole.par;
    return {
      ...hole,
      strokes,
      putts,
      shotsToGreen,
      gir,
      par,
      handicap: courseHole?.handicap ?? hole.handicap,
      yardage: yardageOf(hole.hole, hole.yardage),
      toPar: strokesToPar(strokes, par),
      kind: scoreKind(strokes, par),
      threePutt: putts != null && putts >= 3,
    };
  });
  const flowStands = holes.every((hole, i) => hole.toPar === round.holes[i].toPar);
  const flowHoles = flowStands ? holes : holes.map((hole) => ({ ...hole, runningToPar: null }));

  const nine = (numbers: readonly number[], before: Nine, coursePar?: number | null, teeYards?: number | null): Nine => {
    const onNine = flowHoles.filter((hole) => numbers.includes(hole.hole));
    const total = nineTotal(onNine);
    const par = (course ? coursePar : before.par) ?? sumIfAll(onNine.length === 9 ? onNine.map((hole) => hole.par) : []);
    const yards = tee
      ? teeYards ?? sumIfAll(onNine.length === 9 ? onNine.map((hole) => hole.yardage) : [])
      : yardsCleared ? null : before.yards;
    return { holes: onNine, total, par, toPar: strokesToPar(total, par), putts: puttsOf(onNine), gir: girOf(onNine), yards };
  };

  const frontNine = nine(FRONT_HOLES, round.frontNine, course?.front_nine_par, tee?.front_nine_yardage);
  const backNine = nine(BACK_HOLES, round.backNine, course?.back_nine_par, tee?.back_nine_yardage);
  const played = round.playedNine === "front" ? frontNine : round.playedNine === "back" ? backNine : null;
  const puttsEdited = holes.some((hole, i) => hole.putts !== round.holes[i].putts);
  const girEdited = holes.some((hole, i) => hole.gir !== round.holes[i].gir);
  const scored = holes.filter((hole) => hole.strokes != null);
  const score = scored.length > 0 ? scored.reduce((sum, hole) => sum + hole.strokes!, 0) : null;
  const par = played
    ? played.par
    : (course ? course.par ?? round.par : round.par) ?? sumIfAll(holes.map((hole) => hole.par));
  const complete = played ? played.total != null : scored.length >= 18;
  const toPar = strokesToPar(score, sumIfAll(scored.map((hole) => hole.par)) ?? (complete ? par : null));
  const courseHandicap = !complete
    ? null
    : tee
      ? teeCourseHandicap(tee, round.playedNine)
      : yardsCleared
        ? null
        : round.courseHandicap;
  const roundYards = tee ? tee.total_yardage ?? sumIfAll(holes.map((hole) => hole.yardage)) : yardsCleared ? null : round.yards;
  const scoreCounts = Object.fromEntries(SCORE_KINDS.map((kind) => [kind, 0])) as ScoreCounts;
  for (const hole of holes) if (hole.kind) scoreCounts[hole.kind] += 1;
  return {
    ...round,
    holes: flowHoles,
    frontNine,
    backNine,
    score,
    par,
    toPar,
    putts: puttsEdited || round.putts == null ? puttsOf(holes) : round.putts,
    gir: girEdited || round.gir == null ? girOf(holes) : round.gir,
    yards: played && tee ? played.yards : roundYards,
    scoreCounts,
    holesPlayed: scored.length,
    courseHandicap,
    netScore: courseHandicap != null && score != null ? score - courseHandicap : null,
    worstStretch: flowStands ? round.worstStretch : null,
  };
}

const NO_NINE_FIGURES: NinesDto["front"] = { par: null, to_par: null, putts: null, gir: null, yards: null };

function fromScan(scan: ScannedRoundDto, playedNine: PlayedNine | null = null): Round {
  const holes: HoleScore[] = scan.hole_scores.map((score) => ({
    hole: score.hole_number,
    par: null,
    handicap: null,
    yardage: null,
    strokes: score.strokes,
    putts: score.putts,
    gir: score.green_in_regulation,
    fairway: score.fairway_hit,
    shotsToGreen: score.shots_to_green,
    toPar: null,
    kind: null,
    threePutt: false,
    runningToPar: null,
  }));
  const scanned = scan.course;
  const course: CourseDto | null = scanned && {
    id: null,
    name: scanned.name,
    location: scanned.location,
    par: scanned.par,
    external_course_id: null,
    user_id: null,
    front_nine_par: null,
    back_nine_par: null,
    total_holes: null,
    holes: scanned.holes,
    tees: scanned.tees.map((tee) => ({
      ...tee,
      total_yardage: null,
      front_nine_yardage: null,
      back_nine_yardage: null,
      front_nine_course_handicap: playedNine === "front" ? tee.course_handicap : null,
      back_nine_course_handicap: playedNine === "back" ? tee.course_handicap : null,
      rating_holes: null,
      ratings: [],
      yardage_holes: null,
    })),
  };
  const unread: Round = {
    id: "",
    date: scan.date,
    course: scanned && { id: null, name: scanned.name, location: scanned.location, par: scanned.par },
    teeBox: scan.tee_box,
    holes,
    ...nines(holes, null, null, { front: NO_NINE_FIGURES, back: NO_NINE_FIGURES }),
    score: null,
    par: null,
    toPar: null,
    putts: null,
    gir: null,
    yards: null,
    scoreCounts: Object.fromEntries(SCORE_KINDS.map((kind) => [kind, 0])) as ScoreCounts,
    format: playedNine ? 9 : 18,
    bestRank: null,
    worstRank: null,
    holesPlayed: 0,
    courseHandicap: null,
    netScore: null,
    worstStretch: null,
    playedNine,
  };
  return previewEdits(unread, {}, course, scan.tee_box);
}

export function holesProgress(round: Pick<RoundSummary, "holesPlayed" | "format">) {
  const { holesPlayed: played, format: total } = round;
  return played == null || total == null || played >= total ? null : { played, total };
}

export const Round = { fromSummary, fromDto, detailFromDto, fromScan, previewEdits };

export function roundLine(round: Pick<RoundSummary, "course" | "date" | "score">): string {
  const course = round.course?.name ? formatCourseName(round.course.name) : null;
  return [course, formatDayShort(round.date), round.score].filter((part) => part != null).join(" · ");
}

export function roundDayAndTee(round: Pick<RoundSummary, "date" | "teeBox">): string | null {
  const parts = [formatDayShort(round.date), round.teeBox ? formatTeeName(round.teeBox) : null];
  const known = parts.filter((part) => part != null);
  return known.length > 0 ? known.join(" · ") : null;
}
