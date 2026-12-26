const RELOADED_AT_KEY = "signed-in-page-reload";
const RELOAD_COOLDOWN_MS = 60_000;

function claimReload(): boolean {
  try {
    const last = Number(sessionStorage.getItem(RELOADED_AT_KEY) ?? 0);
    if (Date.now() - last <= RELOAD_COOLDOWN_MS) return false;
    sessionStorage.setItem(RELOADED_AT_KEY, String(Date.now()));
    return true;
  } catch {
    return false;
  }
}

export function reloadOnceForNewDeploy(error: unknown): Promise<never> {
  if (!claimReload()) return Promise.reject(error);
  window.location.reload();
  return new Promise<never>(() => undefined);
}
