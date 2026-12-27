import { Capacitor } from "@capacitor/core";

type Workers = Pick<ServiceWorkerContainer, "register">;

export function keepAppShell(
  mode: string = import.meta.env.MODE,
  native: boolean = Capacitor.isNativePlatform(),
  workers: Workers | null = "serviceWorker" in navigator ? navigator.serviceWorker : null,
): void {
  if (mode !== "production" || native || !workers) return;
  void workers.register("/sw.js", { updateViaCache: "none" }).catch(() => undefined);
}
