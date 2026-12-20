import { pebbleBeachSummary } from "@/testing/fixtures/courses";
import { ScanSetupStep } from "../components/ScanSetupStep";
import type { ScanSetupViewModel } from "../useScanSetupViewModel";

const noop = () => {};

const blank: ScanSetupViewModel = {
  courseSearch: { query: "", setQuery: noop, results: [], searching: false, reset: noop },
  linkedName: undefined,
  customName: undefined,
  pickCourse: noop,
  nameCourse: noop,
  clearCourse: noop,
  tees: [],
  loadingTees: false,
  teeBox: "",
  setTeeBox: noop,
  date: "2026-10-15",
  setDate: noop,
  today: "2026-10-15",
  holes: 18,
  setHoles: noop,
  start: noop,
  reset: noop,
};

export default function ScanSetupStepPreview() {
  return (
    <div className="flex max-w-lg flex-col gap-4">
      <ScanSetupStep setup={blank} />
      <ScanSetupStep
        setup={{ ...blank, courseSearch: { ...blank.courseSearch, query: "Pebble", results: [pebbleBeachSummary] } }}
      />
      <ScanSetupStep
        setup={{ ...blank, linkedName: pebbleBeachSummary.name ?? undefined, tees: [{ name: "Blue", yards: 6545 }, { name: "White", yards: 6120 }, { name: "Red", yards: 5310 }], teeBox: "White" }}
      />
      <ScanSetupStep setup={{ ...blank, customName: "Muni Nine", teeBox: "Gold", holes: 9 }} />
    </div>
  );
}
