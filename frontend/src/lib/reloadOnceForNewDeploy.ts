import { keepTrying } from "./keepTrying";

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

async function siteAnswers(): Promise<boolean> {
  const answer = await fetch("/", { method: "HEAD", cache: "no-store" });
  return answer.ok;
}

export function reloadOnceForNewDeploy(error: unknown): Promise<never> {
  if (!claimReload()) return Promise.reject(error);
  const { pathname } = window.location;

  return new Promise<never>((_, giveUp) => {
    const reloadIfBack = async () => {
      const back = await siteAnswers().catch(() => false);
      if (window.location.pathname !== pathname) {
        giveUp(error);
        return true;
      }
      if (back) window.location.reload();
      return back;
    };
    void reloadIfBack().then((settled) => {
      if (!settled) keepTrying(reloadIfBack);
    });
  });
}
