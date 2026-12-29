import {
  Round as RoundModel,
  courseSummaryFrom,
  type CourseSummary,
  type RoundDetail,
  type RoundEdits,
  type RoundSummary,
} from "@/domain";
import { LONGEST_SAVE_OUTAGE_MS, throughOutage } from "@/data/throughOutage";
import { api } from "@/lib/api";
import type { CourseDto, RoundComparisonDto } from "@/types/api";

export type UpdateRoundBody = {
  hole_scores?: {
    hole_number: number;
    strokes?: number | null;
    putts?: number | null;
    fairway_hit?: boolean | null;
    green_in_regulation?: boolean | null;
  }[];
  tee_box?: string | null;
  notes?: string;
  course_name_played?: string | null;
};

export interface UpdateRequest {
  linkCourseId: string | null;
  body: UpdateRoundBody;
}

export interface RoundsRepository {
  getRoundsForUser(userId: string, limit?: number): Promise<RoundSummary[]>;
  getRound(roundId: string): Promise<RoundDetail>;
  saveRound(round: RoundDetail, edits: RoundEdits, signal?: AbortSignal): Promise<RoundDetail>;
  deleteRound(roundId: string): Promise<void>;
  linkCourse(roundId: string, courseId: string): Promise<RoundSummary>;
  getCourse(courseId: string): Promise<CourseDto>;
  getRoundComparison(userId: string, roundId: string): Promise<RoundComparisonDto | null>;
  searchCourses(query: string, userId?: string): Promise<CourseSummary[]>;
}

export type CourseSearchRepository = Pick<RoundsRepository, "searchCourses">;

export function updateRequestFrom(round: RoundDetail, edits: RoundEdits): UpdateRequest {
  const { course } = edits;
  const linkCourseId =
    course.status === "linked" && course.course.id && course.course.id !== round.linkedCourse?.id
      ? course.course.id
      : null;

  const holeScores = round.holes.map((hole) => {
    const edited = edits.holes[hole.hole];
    return {
      hole_number: hole.hole,
      strokes: edited?.strokes !== undefined ? edited.strokes : hole.strokes,
      putts: edited?.putts !== undefined ? edited.putts : hole.putts,
      fairway_hit: hole.fairway,
      green_in_regulation: edited?.gir !== undefined ? edited.gir : hole.gir,
    };
  });

  let courseNamePlayed: string | null | undefined;
  if (course.status === "custom") courseNamePlayed = course.name;
  else if (round.playedName) courseNamePlayed = null;

  return {
    linkCourseId,
    body: {
      hole_scores: holeScores,
      tee_box: edits.teeBox || null,
      ...(courseNamePlayed !== undefined ? { course_name_played: courseNamePlayed } : {}),
    },
  };
}

export const roundsRepository: RoundsRepository = {
  getRoundsForUser: async (userId, limit = 100) =>
    (await api.getRoundsForUser(userId, limit)).map(RoundModel.fromSummary),
  getRound: async (roundId) => RoundModel.detailFromDto(await api.getRound(roundId)),
  saveRound: async (round, edits, signal) => {
    const { linkCourseId, body } = updateRequestFrom(round, edits);
    const save = async () => {
      if (linkCourseId) await api.linkCourse(round.id, linkCourseId);
      return api.updateRound(round.id, body);
    };
    return RoundModel.detailFromDto(await throughOutage(save, { longestMs: LONGEST_SAVE_OUTAGE_MS, signal }));
  },
  deleteRound: (roundId) => api.deleteRound(roundId),
  linkCourse: async (roundId, courseId) => RoundModel.fromSummary(await api.linkCourse(roundId, courseId)),
  getCourse: (courseId) => api.getCourse(courseId),
  getRoundComparison: (userId, roundId) => api.getRoundComparison(userId, roundId),
  searchCourses: async (query, userId) => (await api.searchCourses(query, userId)).map(courseSummaryFrom),
};
