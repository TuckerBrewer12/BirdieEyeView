import { useDashboardPageViewModel } from "./useDashboardPageViewModel";
import { DashboardMobileLayout } from "./components/DashboardMobileLayout";
import { DashboardDesktopLayout } from "./components/DashboardDesktopLayout";
import { HandicapBreakdownSheet } from "./components/HandicapBreakdownSheet";
import { Alert, AlertDescription, AlertRetry, LoadingState, PageTitle } from "@/brand";

interface DashboardPageProps {
  userId: string;
}

export function DashboardPage({ userId }: DashboardPageProps) {
  const vm = useDashboardPageViewModel(userId);

  if (vm.loading) {
    return <LoadingState>Loading dashboard...</LoadingState>;
  }

  if (!vm.loaded) {
    return (
      <div className="flex flex-col gap-3.5 md:gap-4">
        <PageTitle>Dashboard</PageTitle>
        <Alert tone="danger">
          <AlertDescription>
            {vm.error?.message ?? "Dashboard data failed to load."}
          </AlertDescription>
          <AlertRetry onClick={() => void vm.refetch()} />
        </Alert>
      </div>
    );
  }

  return (
    <>
      <div className="md:hidden">
        <DashboardMobileLayout vm={vm} />
      </div>
      <div className="hidden md:block">
        <DashboardDesktopLayout vm={vm} />
      </div>
      <HandicapBreakdownSheet
        open={vm.handicapSheetOpen}
        onClose={vm.closeHandicapSheet}
        handicapIndex={vm.handicap.index}
        handicapChange={vm.handicap.change}
        handicapVerdict={vm.handicap.verdict}
        whs={vm.whs}
      />
    </>
  );
}
