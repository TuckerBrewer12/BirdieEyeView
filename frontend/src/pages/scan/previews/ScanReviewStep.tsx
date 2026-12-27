import { notesToCheck, strokesToCheck } from "@/domain";
import { backNineCard, nineCard, unsureCard, unsureNineCard } from "@/testing/fixtures/scan";
import { ScanReviewStep } from "../components/ScanReviewStep";
import { asksCourseHoles, reviewedRound, reviewFromScan } from "../scanModel";
import type { ScanReviewViewModel } from "../useScanReviewViewModel";

const noop = () => {};
const draft = reviewFromScan(unsureCard, "2026-10-15");
const backNine = reviewFromScan(backNineCard, "2026-10-15", 9);
const frontNine = reviewFromScan(nineCard, "2026-10-15", 9);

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
  asksCourseHoles: false,
  courseHoles: 18,
  setCourseHoles: noop,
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

const newCourseReview: ScanReviewViewModel = {
  ...nineReview,
  round: reviewedRound(frontNine, null),
  notes: [],
  nine: frontNine.nine,
  asksCourseHoles: asksCourseHoles(frontNine),
  courseHoles: 9,
};

export default function ScanReviewStepPreview() {
  return (
    <div className="flex flex-col gap-10">
      <ScanReviewStep review={review} title="Check your card" manual={false} photoUrls={["/hero/physical-card.jpg"]} onStartOver={noop} />
      <ScanReviewStep review={nineReview} title="Check your card" manual={false} photoUrls={[]} onStartOver={noop} />
      <ScanReviewStep review={newCourseReview} title="Check your card" manual={false} photoUrls={[]} onStartOver={noop} />
    </div>
  );
}
