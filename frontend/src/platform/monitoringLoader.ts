import { useEffect, useState } from "react";

type Monitoring = typeof import("./monitoring");

export interface MonitoringEnv {
  VITE_SENTRY_DSN?: string;
  VITE_SENTRY_ENVIRONMENT?: string;
  VITE_SENTRY_RELEASE?: string;
  VITE_SENTRY_TRACES_SAMPLE_RATE?: string;
  PROD?: boolean;
}

let monitoring: Promise<Monitoring | null> = Promise.resolve(null);

export function loadMonitoring(env: MonitoringEnv): void {
  if (!env.VITE_SENTRY_DSN?.trim()) return;
  monitoring = import("./monitoring").then((loaded) => {
    loaded.startMonitoring(env);
    return loaded;
  });
}

export function whenMonitoring(use: (loaded: Monitoring) => void): void {
  void monitoring.then((loaded) => loaded && use(loaded));
}

export function useMonitoringStarted(): boolean {
  const [started, setStarted] = useState(false);
  useEffect(() => whenMonitoring(() => setStarted(true)), []);
  return started;
}
