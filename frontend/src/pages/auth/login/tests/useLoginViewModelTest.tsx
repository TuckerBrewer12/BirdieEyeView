import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AUTH_MESSAGES, FakeAuth } from "@/testing/fakes/FakeAuth";
import { FakeHandler } from "@/testing/fakes/FakeHandler";
import { queryWrapper } from "../../tests/queryWrapper";
import { useLoginViewModel, type LoginArrival } from "../useLoginViewModel";

function renderVm(auth = new FakeAuth(), arrival: LoginArrival = {}) {
  const view = renderHook(() => useLoginViewModel(auth, arrival), { wrapper: queryWrapper() });
  return { auth, ...view };
}

function pass(ms: number) {
  for (let left = ms; left > 0; left -= 5_000) {
    act(() => {
      vi.advanceTimersByTime(Math.min(5_000, left));
    });
  }
}

describe("useLoginViewModel", () => {
  it("signs in with the typed credentials and then moves on", async () => {
    const { auth, result } = renderVm();
    const signedIn = new FakeHandler();
    act(() => result.current.setEmail("  sam@example.com "));
    act(() => result.current.setPassword("birdie123"));

    act(() => result.current.submit(signedIn.handle));

    await waitFor(() => expect(signedIn.calls).toHaveLength(1));
    expect(auth.logins).toEqual([{ email: "sam@example.com", password: "birdie123" }]);
  });

  it("reports the sign-in in flight", async () => {
    const { auth, result } = renderVm(new FakeAuth().hold("login"));
    expect(result.current.submitting).toBe(false);

    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.submitting).toBe(true));

    act(() => auth.release());
    await waitFor(() => expect(result.current.submitting).toBe(false));
  });

  it("stays put and says why when the password is wrong, with no resend offer", async () => {
    const { result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.badCredentials));
    const signedIn = new FakeHandler();

    act(() => result.current.submit(signedIn.handle));

    await waitFor(() => expect(result.current.error).toBe(AUTH_MESSAGES.badCredentials));
    expect(result.current.canResendVerification).toBe(false);
    expect(signedIn.calls).toHaveLength(0);
  });

  it("offers a fresh link to an unverified account and shows the reply", async () => {
    const { auth, result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.unverified));
    act(() => result.current.setEmail("new@example.com"));
    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.canResendVerification).toBe(true));

    act(() => result.current.resendVerification());

    await waitFor(() => expect(result.current.notice).toBe(AUTH_MESSAGES.verificationSent));
    expect(result.current.error).toBeNull();
    expect(auth.resends).toEqual(["new@example.com"]);
  });

  it("shows why a resend was refused and still offers it", async () => {
    const auth = new FakeAuth()
      .fail("login", AUTH_MESSAGES.unverified)
      .fail("resendVerification", "Too many verification resend attempts.");
    const { result } = renderVm(auth);
    act(() => result.current.setEmail("new@example.com"));
    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.canResendVerification).toBe(true));

    act(() => result.current.resendVerification());

    await waitFor(() => expect(result.current.error).toBe("Too many verification resend attempts."));
    expect(result.current.notice).toBeNull();
    expect(result.current.canResendVerification).toBe(true);
  });

  it("asks for an email before resending to nobody", async () => {
    const { auth, result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.unverified));
    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.canResendVerification).toBe(true));

    act(() => result.current.resendVerification());

    expect(result.current.error).toBe("Enter your email first to resend verification.");
    expect(auth.resends).toEqual([]);
  });

  it("starts from what the last screen handed over, until the next sign-in", async () => {
    const { result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.badCredentials), {
      email: " new@example.com ",
      flash: AUTH_MESSAGES.passwordReset,
    });
    expect(result.current.email).toBe("new@example.com");
    expect(result.current.notice).toBe(AUTH_MESSAGES.passwordReset);

    act(() => result.current.submit(() => {}));

    await waitFor(() => expect(result.current.error).toBe(AUTH_MESSAGES.badCredentials));
    expect(result.current.notice).toBeNull();
  });

  it("marks both fields wrong after a refused sign-in until either is edited", async () => {
    const { result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.badCredentials));
    expect(result.current.credentialsRefused).toBe(false);

    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.credentialsRefused).toBe(true));

    act(() => result.current.setPassword("nope again"));
    expect(result.current.credentialsRefused).toBe(false);

    act(() => result.current.submit(() => {}));
    await waitFor(() => expect(result.current.credentialsRefused).toBe(true));

    act(() => result.current.setEmail("sam@example.com"));
    expect(result.current.credentialsRefused).toBe(false);
  });

  it("leaves the fields unmarked when the account is unverified", async () => {
    const { result } = renderVm(new FakeAuth().fail("login", AUTH_MESSAGES.unverified));

    act(() => result.current.submit(() => {}));

    await waitFor(() => expect(result.current.error).toBe(AUTH_MESSAGES.unverified));
    expect(result.current.credentialsRefused).toBe(false);
  });

  it("after too many tries says how long to wait and holds Sign in until then", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const auth = new FakeAuth().fail("login", AUTH_MESSAGES.tooManyLogins, { status: 429, retryAfterSeconds: 900 });
      const { result } = renderVm(auth);
      act(() => result.current.setEmail("sam@example.com"));

      act(() => result.current.submit(() => {}));

      await waitFor(() => expect(result.current.lockedOut).toBe(true));
      expect(result.current.error).toBe("Too many sign in attempts. Try again in 15 minutes.");
      expect(result.current.credentialsRefused).toBe(false);

      act(() => result.current.submit(() => {}));
      expect(auth.logins).toHaveLength(1);

      pass(30_000);
      expect(result.current.error).toBe("Too many sign in attempts. Try again in 15 minutes.");

      pass(60_000);
      expect(result.current.error).toBe("Too many sign in attempts. Try again in 14 minutes.");

      pass(13 * 60_000);
      expect(result.current.error).toBe("Too many sign in attempts. Try again in 1 minute.");

      pass(25_000);
      expect(result.current.error).toBe("Too many sign in attempts. Try again in a moment.");
      expect(result.current.lockedOut).toBe(true);

      pass(10_000);
      expect(result.current.lockedOut).toBe(false);
      expect(result.current.error).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  it("keeps the server's words when a refusal names no wait", async () => {
    const auth = new FakeAuth().fail("login", AUTH_MESSAGES.tooManyLogins, { status: 429 });
    const { result } = renderVm(auth);

    act(() => result.current.submit(() => {}));

    await waitFor(() => expect(result.current.error).toBe(AUTH_MESSAGES.tooManyLogins));
    expect(result.current.lockedOut).toBe(false);
    expect(result.current.credentialsRefused).toBe(false);
  });
});
