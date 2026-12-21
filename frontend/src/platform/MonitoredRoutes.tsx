import { type ReactNode, useEffect, useMemo } from "react";
import { Routes, createRoutesFromChildren, useLocation } from "react-router-dom";
import { whenMonitoring } from "./monitoringLoader";
import { routeName } from "./routeName";

export function MonitoredRoutes({ children }: { children: ReactNode }) {
  const location = useLocation();
  const routes = useMemo(() => createRoutesFromChildren(children), [children]);
  const name = routeName(routes, location);
  useEffect(() => whenMonitoring((loaded) => loaded.nameRoute(name)), [name, location.key]);
  return <Routes>{children}</Routes>;
}
