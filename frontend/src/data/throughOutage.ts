import { api } from "@/lib/api";
import { keepTrying } from "@/lib/keepTrying";
import { isServerAway } from "@/lib/userFacingErrors";

export const LONGEST_SAVE_OUTAGE_MS = 30_000;
const MOST_RESENDS = 2;

interface OutageRules {
  longestMs: number;
  signal?: AbortSignal;
  isLost?: (error: unknown) => boolean;
}

function serverBack(giveUpAt: number, signal?: AbortSignal): Promise<boolean> {
  return new Promise((resolve) => {
    const settle = (back: boolean) => {
      stopTrying();
      signal?.removeEventListener("abort", onAbort);
      resolve(back);
    };
    const onAbort = () => settle(false);
    const stopTrying = keepTrying(async () => {
      if (Date.now() > giveUpAt) settle(false);
      else if (await api.isServerReady()) settle(true);
      else return false;
      return true;
    });
    signal?.addEventListener("abort", onAbort);
  });
}

export async function throughOutage<T>(
  send: () => Promise<T>,
  { longestMs, signal, isLost = isServerAway }: OutageRules,
): Promise<T> {
  const giveUpAt = Date.now() + longestMs;
  for (let resends = 0; ; resends += 1) {
    try {
      return await send();
    } catch (error) {
      if (resends === MOST_RESENDS || signal?.aborted || !isLost(error)) throw error;
      if (!(await serverBack(giveUpAt, signal))) throw error;
    }
  }
}
