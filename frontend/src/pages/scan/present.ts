import type { ReviewNote } from "@/domain";

const sentenceCase = (text: string) => `${text.charAt(0).toUpperCase()}${text.slice(1)}`;

export function holeList(holes: readonly number[]): string {
  if (holes.length === 0) return "";
  if (holes.length === 1) return `hole ${holes[0]}`;
  return `holes ${holes.slice(0, -1).join(", ")} and ${holes[holes.length - 1]}`;
}

export function ringedBelow(holes: readonly number[]): string {
  const list = holeList(holes);
  if (!list) return "";
  return `${sentenceCase(list)} ${holes.length === 1 ? "is" : "are"} ringed below.`;
}

export function holesToCheck(ringed: readonly number[], notes: readonly ReviewNote[]): number {
  return new Set([...ringed, ...notes.flatMap(({ hole }) => (hole == null ? [] : [hole]))]).size;
}

export interface ReviewReason {
  where: string | null;
  message: string;
}

export function reviewReasons(notes: readonly ReviewNote[]): ReviewReason[] {
  const holesByMessage = new Map<string, number[]>();
  for (const { hole, message } of notes) {
    holesByMessage.set(message, [...(holesByMessage.get(message) ?? []), ...(hole == null ? [] : [hole])]);
  }
  return [...holesByMessage].map(([message, holes]) => ({ where: sentenceCase(holeList(holes)) || null, message }));
}

const SCAN_FAILED = "Couldn't read this card.";

export function scanFailure(error: string): { title: string; detail: string } {
  const detail = error.startsWith(SCAN_FAILED) ? error.slice(SCAN_FAILED.length).trim() : error;
  return { title: SCAN_FAILED, detail };
}

export const SLOW_READ_NOTE = "Taking longer than usual. You can keep waiting, or cancel and try another photo.";
