import { withSentryReactRouterV7Routing } from "@sentry/react";
import { Routes } from "react-router-dom";

export const MonitoredRoutes = withSentryReactRouterV7Routing(Routes);
