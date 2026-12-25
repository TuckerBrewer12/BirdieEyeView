import { matchQuery, type Query, type QueryClient, type QueryKey } from "@tanstack/react-query";
import type { AuthState } from "@/context/auth";
import { sessionTokenUserId } from "@/lib/sessionToken";
import { forgetPreference, readPreference, writePreference } from "./devicePreferences";
import { queryKeys } from "./queryKeys";

const LAST_VISIT_KEY = "bev_last_visit";
const LAST_CHANGE_KEY = "bev_last_change";
const SAVE_DELAY_MS = 1000;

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
    queryKeys.pendingFriendships(userId),
  ];
}

function parseVisit(saved: string | null): SavedVisit | null {
  try {
    return JSON.parse(saved ?? "null") as SavedVisit | null;
  } catch {
    return null;
  }
}

function readLastVisit(shape: string): SavedVisit | null {
  const userId = sessionTokenUserId();
  const saved = parseVisit(readPreference(LAST_VISIT_KEY));
  if (userId !== null && saved?.session?.userId === userId && saved.shape === shape) return saved;
  forgetPreference(LAST_VISIT_KEY);
  return null;
}

function isCurrent({ status, isInvalidated }: Query["state"]): boolean {
  return status === "success" && !isInvalidated;
}

function isEmailVerification(query: Query): boolean {
  return query.queryKey[0] === queryKeys.emailVerification("")[0];
}

export function keepLastVisit(client: QueryClient, shape: string): LastVisit {
  const saved = readLastVisit(shape);
  let session: AuthState | null = null;
  let crashed = false;
  let saving: ReturnType<typeof setTimeout> | undefined;

  const save = () => {
    if (crashed || !session?.userId || session.userId !== sessionTokenUserId()) return;
    const lastChange = Number(readPreference(LAST_CHANGE_KEY) ?? 0);
    const changing = client.isMutating() > 0;
    const answers = savedKeys(session.userId)
      .flatMap((queryKey) => client.getQueryCache().findAll({ queryKey }))
      .filter(({ state }) => !changing && isCurrent(state) && state.dataUpdatedAt > lastChange)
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
    forgetPreference(LAST_CHANGE_KEY);
  };
  const signedInAs = (next: AuthState, userId: string) => {
    session = next;
    for (const queryKey of savedKeys(userId)) client.setQueryDefaults(queryKey, { gcTime: Infinity });
  };

  if (saved?.session.userId) {
    signedInAs(saved.session, saved.session.userId);
    for (const [queryKey, data, updatedAt] of saved.answers) client.setQueryData(queryKey, data, { updatedAt });
  }

  client.getQueryCache().subscribe((event) => {
    if (event.type !== "updated" || !session?.userId) return;
    if (!savedKeys(session.userId).some((queryKey) => matchQuery({ queryKey }, event.query))) return;
    if (event.action.type === "invalidate") forgetPreference(LAST_VISIT_KEY);
    if (event.action.type === "invalidate" || event.action.type === "success") saveSoon();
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
    session: saved?.session ?? null,
    sessionIs(next) {
      if (session && session.userId !== next.userId) {
        forget();
        client.removeQueries({ predicate: (query) => !isEmailVerification(query) });
      }
      if (next.userId) {
        signedInAs(next, next.userId);
        saveSoon();
      } else {
        session = null;
        forget();
      }
    },
    pageCrashed() {
      crashed = true;
      forget();
    },
  };
}
