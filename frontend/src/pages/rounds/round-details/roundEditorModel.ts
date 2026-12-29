import { chooseCompatibleTee, teeColors } from "@/domain/course";
import type { CourseEdit, HoleEdits, RoundDetail, RoundEdits } from "@/domain";
import type { CourseDto } from "@/types/api";

export type RoundEditor = { editing: false } | ({ editing: true } & RoundEdits);

export type OpenRoundEditor = Extract<RoundEditor, { editing: true }>;

export type RoundEditAction =
  | { type: "start"; round: RoundDetail }
  | { type: "stop" }
  | { type: "saved"; edits: RoundEdits }
  | { type: "setScore"; hole: number; field: "strokes" | "putts"; value: number | null }
  | { type: "setGir"; hole: number; value: boolean | null }
  | { type: "setTeeBox"; teeBox: string }
  | { type: "linkCourse"; course: CourseDto }
  | { type: "useCustomName"; name: string }
  | { type: "changeCourse" }
  | { type: "restoreCourse"; round: RoundDetail };

export const closedEditor: RoundEditor = { editing: false };

function courseEditFromRound(round: RoundDetail): CourseEdit {
  if (round.linkedCourse) return { status: "linked", course: round.linkedCourse };
  if (round.playedName) return { status: "custom", name: round.playedName };
  return { status: "picking" };
}

function holesFrom(round: RoundDetail): HoleEdits {
  const holes: HoleEdits = {};
  for (const hole of round.holes) holes[hole.hole] = { strokes: hole.strokes, putts: hole.putts };
  return holes;
}

function teeOnCourse(current: string, course: CourseDto): string {
  const tees = teeColors(course);
  if (tees.length === 0) return current;
  if (current.trim()) {
    const matched = chooseCompatibleTee(current, tees);
    if (matched) return matched;
  }
  return tees.length === 1 ? tees[0] : "";
}

function sameEdits(a: RoundEdits, b: RoundEdits): boolean {
  return a.holes === b.holes && a.teeBox === b.teeBox && a.course === b.course;
}

export function roundEditor(state: RoundEditor, action: RoundEditAction): RoundEditor {
  if (action.type === "start") {
    return {
      editing: true,
      holes: holesFrom(action.round),
      teeBox: action.round.teeBox ?? "",
      course: courseEditFromRound(action.round),
    };
  }
  if (action.type === "stop") return closedEditor;
  if (!state.editing) return state;

  switch (action.type) {
    case "saved":
      return sameEdits(state, action.edits) ? closedEditor : state;
    case "setScore":
      return {
        ...state,
        holes: {
          ...state.holes,
          [action.hole]: { ...state.holes[action.hole], [action.field]: action.value },
        },
      };
    case "setGir":
      return {
        ...state,
        holes: { ...state.holes, [action.hole]: { ...state.holes[action.hole], gir: action.value } },
      };
    case "setTeeBox":
      return { ...state, teeBox: action.teeBox };
    case "linkCourse":
      return {
        ...state,
        course: { status: "linked", course: action.course },
        teeBox: teeOnCourse(state.teeBox, action.course),
      };
    case "useCustomName":
      return { ...state, course: { status: "custom", name: action.name } };
    case "changeCourse":
      return { ...state, course: { status: "picking" } };
    case "restoreCourse":
      return { ...state, course: courseEditFromRound(action.round) };
  }
}

function sameCourse(a: CourseEdit, b: CourseEdit): boolean {
  if (a.status === "linked" && b.status === "linked") return a.course.id === b.course.id;
  if (a.status === "custom" && b.status === "custom") return a.name === b.name;
  return a.status === b.status;
}

export function editorChanged(editor: RoundEditor, round: RoundDetail | undefined): boolean {
  if (!editor.editing || !round) return false;
  const holeChanged = round.holes.some((hole) => {
    const edit: HoleEdits[number] | undefined = editor.holes[hole.hole];
    if (edit === undefined) return false;
    return (
      (edit.strokes !== undefined && edit.strokes !== hole.strokes) ||
      (edit.putts !== undefined && edit.putts !== hole.putts) ||
      (edit.gir !== undefined && edit.gir !== hole.gir)
    );
  });
  if (holeChanged) return true;
  if (editor.teeBox !== (round.teeBox ?? "")) return true;
  return !sameCourse(editor.course, courseEditFromRound(round));
}
