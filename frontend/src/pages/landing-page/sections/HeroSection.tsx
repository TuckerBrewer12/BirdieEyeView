import { Suspense } from "react";
import { Camera } from "lucide-react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { Alert, AlertDescription, Button, FileButton, PageTitle } from "@/brand";
import { tokens } from "@/brand/theme";
import { lazyWithPreload, usePreloadAfterPageLoad } from "@/lib/lazyWithPreload";
import { useFilePreview } from "@/platform/useFilePreview";
import { ScannerDemo } from "../components/ScannerDemo";
import type { TryItYourselfViewModel } from "../useTryItYourselfViewModel";

const ScanningCard = lazyWithPreload(() => import("./TryItCards").then((m) => m.ScanningCard));
const SetupCard = lazyWithPreload(() => import("./TryItCards").then((m) => m.SetupCard));
const PlayerCard = lazyWithPreload(() => import("./TryItCards").then((m) => m.PlayerCard));
const TRY_IT_CARDS = [ScanningCard, SetupCard, PlayerCard];

export function HeroSection({ viewModel }: { viewModel: TryItYourselfViewModel }) {
  const previewUrl = useFilePreview(viewModel.photo);
  usePreloadAfterPageLoad(TRY_IT_CARDS);

  return (
    <section className="mx-auto grid w-full max-w-276 items-center gap-10 px-5 pt-6 pb-16 md:px-6 md:pt-14 md:pb-18 lg:flex-1 lg:grid-cols-2 lg:content-center lg:gap-14 2xl:max-w-320">
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={tokens.motion.entrance}
        className="flex flex-col gap-4 md:gap-5"
      >
        <PageTitle size="display">Scan your scorecard.</PageTitle>
        <p className="max-w-105 text-lg text-muted-foreground">
          Course, tees and every score, read from one photo.
        </p>
        <div className="mt-1 flex flex-col gap-3 md:mt-2 md:flex-row md:items-center">
          <FileButton size="lg" accept="image/*" onFile={viewModel.pickPhoto}>
            <Camera data-icon="inline-start" />
            Try it with a photo
          </FileButton>
          <Button variant="outline" size="lg" className="max-md:hidden" render={<Link to="/register" />}>
            Sign up free
          </Button>
          <p className="text-center text-sm text-muted-foreground md:hidden">
            or{" "}
            <Button variant="link" className="font-semibold" render={<Link to="/register" />}>
              sign up free
            </Button>
          </p>
        </div>
        <p className="hidden text-body text-muted-foreground md:block">No account needed to try.</p>
      </motion.div>

      <AnimatePresence mode="wait">
        {viewModel.step === "processing" ? (
          <motion.div
            key="processing"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: tokens.motion.scanStep.processing }}
          >
            <Suspense fallback={null}>
              <ScanningCard viewModel={viewModel} previewUrl={previewUrl} />
            </Suspense>
          </motion.div>
        ) : viewModel.playerChoice ? (
          <motion.div
            key="player"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: tokens.motion.scanStep.upload }}
          >
            <Suspense fallback={null}>
              <PlayerCard viewModel={viewModel} choice={viewModel.playerChoice} />
            </Suspense>
          </motion.div>
        ) : viewModel.photo ? (
          <motion.div
            key="setup"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ duration: tokens.motion.scanStep.upload }}
          >
            <Suspense fallback={null}>
              <SetupCard viewModel={viewModel} photo={viewModel.photo} previewUrl={previewUrl} />
            </Suspense>
          </motion.div>
        ) : (
          <motion.div
            key="photo"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            transition={{ ...tokens.motion.entrance, delay: 0.1 }}
            className="relative mt-2 md:mt-0"
          >
            <ScannerDemo />
            {viewModel.error && (
              <Alert tone="danger" className="mt-4">
                <AlertDescription>{viewModel.error}</AlertDescription>
              </Alert>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
