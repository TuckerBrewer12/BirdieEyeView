import { notesToCheck, strokesToCheck } from "@/domain";
import { backNineCard, unsureCard, unsureNineCard } from "@/testing/fixtures/scan";
import { ScanReviewStep } from "../components/ScanReviewStep";
import { reviewedRound, reviewFromScan } from "../scanModel";
import type { ScanReviewViewModel } from "../useScanReviewViewModel";

const noop = () => {};
const draft = reviewFromScan(unsureCard, "2026-10-15");
const backNine = reviewFromScan(backNineCard, "2026-10-15", 9);

const review: ScanReviewViewModel = {
  round: reviewedRound(draft, null),
  toCheck: strokesToCheck(draft.scan),
  notes: notesToCheck(draft.scan),
  setStrokes: noop,
  setPutts: noop,
  recordsShots: false,
  setShots: noop,
  setGir: noop,
  courseSearch: { query: "", setQuery: noop, results: [], searching: false, reset: noop },
  linkedName: undefined,
  customName: undefined,
  nameToKeep: draft.course.name,
  courseMissing: true,
  courseInvalid: false,
  pickCourse: noop,
  nameCourse: noop,
  changeCourse: noop,
  nine: draft.nine,
  setNine: noop,
  tees: [],
  teeBox: draft.teeBox ?? "",
  setTeeBox: noop,
  date: draft.date,
  setDate: noop,
  today: draft.date,
  saving: false,
  canSave: true,
  error: null,
  save: noop,
  reset: noop,
};

const nineReview: ScanReviewViewModel = {
  ...review,
  round: reviewedRound(backNine, null),
  toCheck: [],
  notes: notesToCheck(unsureNineCard).slice(0, 1),
  nine: backNine.nine,
};

export default function ScanReviewStepPreview() {
  return (
    <div className="flex flex-col gap-10">
      <ScanReviewStep review={review} title="Check your card" manual={false} photoUrl="/hero/physical-card.jpg" onStartOver={noop} />
      <ScanReviewStep review={nineReview} title="Check your card" manual={false} photoUrl={null} onStartOver={noop} />
    </div>
  );
}
