import type { ReviewNote } from "@/domain";
import type { PhotoFailure } from "@/domain/scanReport";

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

const TITLE_FOR_BOTH: Record<PhotoFailure["about"], string> = {
  photo: "Couldn't read either photo.",
  pair: "Couldn't read these photos together.",
  card: SCAN_FAILED,
};

const withoutTitle = (message: string) =>
  message.startsWith(SCAN_FAILED) ? message.slice(SCAN_FAILED.length).trim() : message;

function failureTitle(photos: readonly PhotoFailure[]): string {
  if (photos.length === 0) return SCAN_FAILED;
  if (photos.length === 1) return `Couldn't read photo ${photos[0].photo}.`;
  return TITLE_FOR_BOTH[photos[0].about];
}

export function scanFailure(error: string, photos: readonly PhotoFailure[]): { title: string; detail: string } {
  const sameReason = photos.every(({ message }) => message === error);
  const detail = sameReason
    ? withoutTitle(error)
    : photos.map(({ photo, message }) => `Photo ${photo}: ${withoutTitle(message)}`).join(" ");
  return { title: failureTitle(photos), detail };
}

export interface CardPhoto {
  url: string;
  label: string;
}

export function cardPhotos(urls: readonly (string | null)[]): CardPhoto[] {
  const labelOf = (i: number) => (urls.length > 1 ? `Your scorecard, ${i + 1} of ${urls.length}` : "Your scorecard");
  return urls.flatMap((url, i) => (url ? [{ url, label: labelOf(i) }] : []));
}

export const SLOW_READ_NOTE = "Taking longer than usual. You can keep waiting, or cancel and try another photo.";
