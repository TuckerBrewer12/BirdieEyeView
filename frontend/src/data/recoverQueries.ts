import type { Query, QueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { keepTrying } from "@/lib/keepTrying";
import { isServerAway } from "@/lib/userFacingErrors";

const failedOnScreen = {
  type: "active",
  predicate: (query: Query) => query.state.status === "error" && isServerAway(query.state.error),
} as const;

export function recoverQueries(client: QueryClient): void {
  let trying = false;
  const stillFailing = () => client.getQueryCache().findAll(failedOnScreen).length > 0;

  client.getQueryCache().subscribe((event) => {
    if (trying || event.type !== "updated" || event.action.type !== "error") return;
    if (!isServerAway(event.action.error)) return;
    trying = true;
    keepTrying(async () => {
      if (stillFailing()) {
        if (!(await api.isServerReady())) return false;
        await client.refetchQueries(failedOnScreen);
        if (stillFailing()) return false;
      }
      trying = false;
      return true;
    });
  });
}
