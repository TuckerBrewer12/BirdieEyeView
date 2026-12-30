import { HolePicker } from "@/brand/components/HolePicker";
import type { HoleScore } from "@/domain";

const hole: HoleScore = {
  hole: 5,
  par: 4,
  handicap: 5,
  yardage: 377,
  strokes: 5,
  putts: 2,
  gir: false,
  shotsToGreen: null,
  fairway: null,
  toPar: 1,
  kind: "bogey",
  threePutt: false,
  runningToPar: null,
};

const firstHole: HoleScore = { ...hole, hole: 1, handicap: 1, strokes: 11, putts: 1, toPar: 7, kind: "quad" };

const ignore = () => undefined;

function Picker({ shown, previousHole, nextHole }: { shown: HoleScore; previousHole: number | null; nextHole: number | null }) {
  return (
    <div className="relative h-sheet-tall overflow-hidden rounded-2xl bg-border-strong">
      <HolePicker
        open
        contained
        initialFocus={false}
        hole={shown}
        previousHole={previousHole}
        nextHole={nextHole}
        onClose={ignore}
        onStep={ignore}
        onPickStrokes={ignore}
        onTypeStrokes={ignore}
        onPickPutts={ignore}
        onTypePutts={ignore}
        onGirChange={ignore}
      />
    </div>
  );
}

export default function HolePickerPreview() {
  return (
    <div className="grid max-w-preview gap-6">
      <Picker shown={hole} previousHole={4} nextHole={6} />
      <Picker shown={firstHole} previousHole={null} nextHole={2} />
    </div>
  );
}
