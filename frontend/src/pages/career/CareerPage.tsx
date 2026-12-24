import { Trophy } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, AlertDescription, AlertRetry, Button, EmptyCard, LoadingState, PageHeader, PageTitle } from "@/brand";
import { CareerDesktopLayout } from "./components/CareerDesktopLayout";
import { CareerMobileLayout } from "./components/CareerMobileLayout";
import { EMPTY_COPY, EMPTY_MESSAGE } from "./present";
import { useCareerPageViewModel } from "./useCareerPageViewModel";

export function CareerPage({ userId }: { userId: string }) {
  const vm = useCareerPageViewModel(userId);
  const navigate = useNavigate();

  if (vm.loading) return <LoadingState>Loading career…</LoadingState>;

  if (!vm.career || !vm.figures) {
    return (
      <div className="flex flex-col gap-3.5 md:gap-4">
        <PageTitle>Career</PageTitle>
        <Alert tone="danger">
          <AlertDescription>{vm.loadError ?? "Could not load your career."}</AlertDescription>
          <AlertRetry onClick={vm.retry} />
        </Alert>
      </div>
    );
  }

  if (vm.showEmpty) {
    return (
      <div className="flex flex-col gap-2 pt-2">
        <PageTitle>Career</PageTitle>
        <EmptyCard
          icon={<Trophy />}
          title={EMPTY_COPY.title}
          action={<Button size="lg" render={<Link to="/scan" />}>{EMPTY_COPY.scan}</Button>}
          className="mt-2"
        >
          {EMPTY_MESSAGE}
        </EmptyCard>
      </div>
    );
  }

  const layout = {
    vm,
    career: vm.career,
    figures: vm.figures,
    onOpenRound: (roundId: string) => navigate(`/rounds/${roundId}`),
  };

  return (
    <>
      <PageHeader title="Career" revealAt={100} />
      <div className="md:hidden">
        <CareerMobileLayout {...layout} />
      </div>
      <div className="hidden md:block">
        <CareerDesktopLayout {...layout} />
      </div>
    </>
  );
}
