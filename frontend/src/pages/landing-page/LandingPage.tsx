import { Suspense } from "react";
import { lazyWithPreload, usePreloadAfterPageLoad } from "@/lib/lazyWithPreload";
import { PublicNav } from "./components/PublicNav";
import { HeroSection } from "./sections/HeroSection";
import { useTryItYourselfViewModel } from "./useTryItYourselfViewModel";

const ScannedSection = lazyWithPreload(() => import("./sections/ScannedSection").then((m) => m.ScannedSection));
const AFTER_SCAN = [ScannedSection];

export function LandingPage({ alreadyOnScreen = false }: { alreadyOnScreen?: boolean }) {
  const viewModel = useTryItYourselfViewModel();
  usePreloadAfterPageLoad(AFTER_SCAN);
  return (
    <div className="flex min-h-screen flex-col bg-card md:bg-background">
      <PublicNav />
      {viewModel.step === "review" ? (
        <Suspense fallback={null}>
          <ScannedSection viewModel={viewModel} />
        </Suspense>
      ) : (
        <HeroSection viewModel={viewModel} alreadyOnScreen={alreadyOnScreen} />
      )}
    </div>
  );
}
