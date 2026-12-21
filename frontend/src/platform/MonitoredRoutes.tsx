import { withSentryReactRouterV7Routing } from "@sentry/react";
import type { ComponentProps } from "react";
import { Routes } from "react-router-dom";
import { useMonitoringStarted } from "./monitoringLoader";

const SentryRoutes = withSentryReactRouterV7Routing(Routes);

export function MonitoredRoutes(props: ComponentProps<typeof Routes>) {
  useMonitoringStarted();
  return <SentryRoutes {...props} />;
}
