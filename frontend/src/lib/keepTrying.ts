const LONGEST_WAIT_AT_FIRST_MS = 3000;
const LONG_OUTAGE_AFTER_TRIES = 20;
const LONG_OUTAGE_WAIT_MS = 10_000;

export function waitBeforeTry(tries: number, spread: number = Math.random()): number {
  const wait = tries < LONG_OUTAGE_AFTER_TRIES
    ? Math.min((tries + 1) * 1000, LONGEST_WAIT_AT_FIRST_MS)
    : LONG_OUTAGE_WAIT_MS;
  return wait * (1 + spread * 0.3);
}

export function keepTrying(attempt: () => Promise<boolean>): () => void {
  let stopped = false;
  let timer: ReturnType<typeof setTimeout>;

  async function tryNow(tries: number): Promise<void> {
    const worked = await attempt().catch(() => false);
    if (!worked && !stopped) tryAfterWait(tries + 1);
  }

  function tryAfterWait(tries: number): void {
    timer = setTimeout(() => void tryNow(tries), waitBeforeTry(tries));
  }

  tryAfterWait(0);
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
