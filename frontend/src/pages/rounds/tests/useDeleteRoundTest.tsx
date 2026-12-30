import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect } from "vitest";
import type { ReactNode } from "react";
import { queryKeys } from "@/data/queryKeys";
import type { RoundSummary } from "@/domain";
import { storedRounds } from "@/testing/fixtures/rounds";
import { FakeRoundsRepository, type FakeRoundsRepositorySeed } from "@/testing/fakes/FakeRoundsRepository";
import { useDeleteRound } from "../useDeleteRound";

function setup(seed: FakeRoundsRepositorySeed = { rounds: storedRounds }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const repository = new FakeRoundsRepository(seed);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { result } = renderHook(() => useDeleteRound("user-1", repository), { wrapper });
  const listed = () => client.getQueryData<RoundSummary[]>(queryKeys.rounds("user-1"))?.map((round) => round.id);
  return { client, repository, result, listed };
}

describe("useDeleteRound", () => {
  it("takes only the deleted round out of the cached list, and still refreshes it", async () => {
    const { client, repository, result, listed } = setup();
    client.setQueryData(queryKeys.rounds("user-1"), await repository.getRoundsForUser());
    const before = listed();

    act(() => result.current.mutate("round-4"));
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(before).toContain("round-4");
    expect(listed()).toEqual(before?.filter((id) => id !== "round-4"));
    expect(client.getQueryState(queryKeys.rounds("user-1"))?.isInvalidated).toBe(true);
  });

  it("leaves the list uncached when nothing had loaded it", async () => {
    const { result, listed } = setup();

    act(() => result.current.mutate("round-4"));
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(listed()).toBeUndefined();
  });
});
