import { StrictMode } from "react";
import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AUTH_MESSAGES, FakeAuth } from "@/testing/fakes/FakeAuth";
import { queryWrapper } from "../../tests/queryWrapper";
import { useVerifyEmailViewModel } from "../useVerifyEmailViewModel";

function renderVm(token: string, auth = new FakeAuth(), userId: string | null = null) {
  const Queries = queryWrapper();
  const view = renderHook(() => useVerifyEmailViewModel(auth, { userId }, token), {
    wrapper: ({ children }) => (
      <StrictMode>
        <Queries>{children}</Queries>
      </StrictMode>
    ),
  });
  return { auth, ...view };
}

describe("useVerifyEmailViewModel", () => {
  it("spends the token once on arrival, even mounted twice, and reports it verified", async () => {
    const { auth, result } = renderVm("verify-token", new FakeAuth(), "user-1");
    expect(result.current.status).toBe("verifying");

    await waitFor(() => expect(result.current.status).toBe("verified"));
    expect(result.current.error).toBeNull();
    expect(auth.verifiedTokens).toEqual(["verify-token"]);
  });

  it("continues into the app once the link has signed the account in", () => {
    expect(renderVm("verify-token", new FakeAuth(), "user-1").result.current.continueTo).toBe("/");
  });

  it("continues to sign in when no session came back", () => {
    expect(renderVm("verify-token").result.current.continueTo).toBe("/login");
  });

  it("reports a spent or old link as expired", async () => {
    const { result } = renderVm("old-token", new FakeAuth().fail("verifyEmail", AUTH_MESSAGES.badVerifyToken));

    await waitFor(() => expect(result.current.status).toBe("expired"));
    expect(result.current.error).toBeNull();
  });

  it("shows any other failure as it is", async () => {
    const { result } = renderVm("verify-token", new FakeAuth().fail("verifyEmail", "Too many requests."));

    await waitFor(() => expect(result.current.status).toBe("failed"));
    expect(result.current.error).toBe("Too many requests.");
  });

  it("treats a link with no token as expired and sends nothing", () => {
    const { auth, result } = renderVm("  ");

    expect(result.current.status).toBe("expired");
    expect(auth.verifiedTokens).toEqual([]);
  });
});
