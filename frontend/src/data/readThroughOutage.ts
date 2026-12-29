import { api } from "@/lib/api";
import { keepTrying } from "@/lib/keepTrying";
import { scanFailureOf } from "@/lib/scanReports";

export const LONGEST_OUTAGE_MS = 60_000;
const MOST_RESENDS = 2;

function lostOnTheWay(error: unknown): boolean {
  const { category, http_status } = scanFailureOf(error);
  return category === "network_error" || [502, 503, 504].includes(http_status ?? 0);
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

export async function readThroughOutage<T>(read: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const giveUpAt = Date.now() + LONGEST_OUTAGE_MS;
  for (let resends = 0; ; resends += 1) {
    try {
      return await read();
    } catch (error) {
      if (resends === MOST_RESENDS || signal?.aborted || !lostOnTheWay(error)) throw error;
      if (!(await serverBack(giveUpAt, signal))) throw error;
    }
  }
}
