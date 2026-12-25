import { type QueryClient, type QueryKey } from "@tanstack/react-query";
import type { AuthState } from "@/context/auth";
import { sessionTokenUserId } from "@/lib/sessionToken";
import { forgetPreference, readPreference, writePreference } from "./devicePreferences";
import { queryKeys } from "./queryKeys";

const LAST_VISIT_KEY = "bev_last_visit";
const LAST_CHANGE_KEY = "bev_last_change";
const SAVE_DELAY_MS = 1000;
const MAX_AGE_MS = 14 * 24 * 60 * 60_000;

type SavedAnswer = [key: QueryKey, data: unknown, updatedAt: number];

interface SavedVisit {
  shape: string;
  session: AuthState;
  answers: SavedAnswer[];
}

export interface LastVisit {
  readonly session: AuthState | null;
  sessionIs(session: AuthState): void;
  pageCrashed(): void;
}

function savedKeys(userId: string): QueryKey[] {
  return [
    queryKeys.dashboard(userId),
    queryKeys.user(userId),
    queryKeys.goalReport(userId),
    queryKeys.rounds(userId),
  ];
}

function isRecent([, , updatedAt]: SavedAnswer): boolean {
  const age = Date.now() - updatedAt;
  return age >= 0 && age < MAX_AGE_MS;
}

function readLastVisit(shape: string): SavedVisit | null {
  const userId = sessionTokenUserId();
  try {
    const saved = JSON.parse(readPreference(LAST_VISIT_KEY) ?? "null") as SavedVisit | null;
    if (saved && userId !== null && saved.session.userId === userId && saved.shape === shape) {
      return { ...saved, answers: saved.answers.filter(isRecent) };
    }
    forgetPreference(LAST_VISIT_KEY);
  } catch {
    forgetPreference(LAST_VISIT_KEY);
  }
  return null;
}

export function keepLastVisit(client: QueryClient, shape: string): LastVisit {
  const saved = readLastVisit(shape);
  let session = saved?.session ?? null;
  let off = !shape;
  let saving: ReturnType<typeof setTimeout> | undefined;

  const save = () => {
    if (off || !session?.userId || session.userId !== sessionTokenUserId()) return;
    const lastChange = Number(readPreference(LAST_CHANGE_KEY) ?? 0);
    const answers = savedKeys(session.userId)
      .flatMap((queryKey) => client.getQueryCache().findAll({ queryKey }))
      .filter(({ state }) => client.isMutating() === 0 && !state.isInvalidated && state.dataUpdatedAt > lastChange)
      .map(({ queryKey, state }): SavedAnswer => [queryKey, state.data, state.dataUpdatedAt]);
    forgetPreference(LAST_VISIT_KEY);
    writePreference(LAST_VISIT_KEY, JSON.stringify({ shape, session, answers } satisfies SavedVisit));
  };
  const saveSoon = () => {
    clearTimeout(saving);
    saving = setTimeout(save, SAVE_DELAY_MS);
  };
  const forget = () => {
    clearTimeout(saving);
    forgetPreference(LAST_VISIT_KEY);
  };

  for (const [name] of savedKeys("")) client.setQueryDefaults([name], { gcTime: Infinity });
  for (const [queryKey, data, updatedAt] of saved?.answers ?? []) client.setQueryData(queryKey, data, { updatedAt });

  client.getQueryCache().subscribe((event) => {
    if (event.type === "updated" && event.action.type === "success") saveSoon();
  });

  client.getMutationCache().subscribe((event) => {
    if (event.type !== "updated") return;
    if (event.action.type === "pending" || event.action.type === "error") {
      forgetPreference(LAST_VISIT_KEY);
      writePreference(LAST_CHANGE_KEY, String(Date.now()));
    }
    saveSoon();
  });

  return {
    session,
    sessionIs(next) {
      if (session?.userId !== next.userId) {
        forget();
        const [verification] = queryKeys.emailVerification("");
        if (session) client.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== verification });
      }
      session = next.userId ? next : null;
      if (session) saveSoon();
    },
    pageCrashed() {
      off = true;
      forget();
    },
  };
}
