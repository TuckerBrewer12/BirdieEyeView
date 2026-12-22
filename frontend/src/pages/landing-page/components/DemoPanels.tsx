import { motion } from "framer-motion";
import { Card, CardContent, CardFactsForm, RoundPreview } from "@/brand";
import { tokens } from "@/brand/theme";
import type { CardFacts } from "@/domain/scan";
import { SAMPLE_ROUND } from "../sampleRound";

const DEMO_MOTION = tokens.motion.demo;

const DEMO_FACTS: CardFacts = {
  name: "T",
  holes: 18,
  writtenAs: "toPar",
  putts: true,
  shotsToGreen: true,
  rowOrder: ["score", "shots", "putts"],
  nameRow: "score",
};

const noop = () => {};

export function SetupPanel() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: DEMO_MOTION.recedeScale }}
      inert
      className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center px-4 pt-4 pb-16 sm:px-6"
    >
      <Card className="w-full max-w-md max-sm:scale-80">
        <CardContent>
          <CardFactsForm card={DEMO_FACTS} onChange={noop} idPrefix="demo" />
        </CardContent>
      </Card>
    </motion.div>
  );
}

export function ReadRound() {
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: DEMO_MOTION.crossfade }}
      className="pointer-events-none absolute inset-x-4 bottom-16 z-10 sm:inset-x-8"
    >
      <Card data-slot="sample-round">
        <CardContent>
          <RoundPreview variant="summary" holes="strip" frame="none" round={SAMPLE_ROUND} />
        </CardContent>
      </Card>
    </motion.div>
  );
}
