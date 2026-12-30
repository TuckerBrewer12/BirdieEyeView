import { Component, type ReactNode } from "react";
import { whenMonitoring } from "@/platform/monitoringLoader";
import { forgetKeptReview } from "@/pages/scan/keptReview";
import { CrashedPage } from "./CrashedPage";

export class AppErrorBoundary extends Component<
  { children: ReactNode; onCrash?: () => void },
  { crashed: boolean }
> {
  override state = { crashed: false };

  static getDerivedStateFromError() {
    return { crashed: true };
  }

  override componentDidCatch(error: unknown) {
    this.props.onCrash?.();
    forgetKeptReview();
    whenMonitoring((loaded) => loaded.reportCrash(error));
  }

  override render() {
    return this.state.crashed ? <CrashedPage /> : this.props.children;
  }
}
