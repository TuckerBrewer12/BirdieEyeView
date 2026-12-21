import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FakeAuth } from "@/testing/fakes/FakeAuth";
import { queryWrapper } from "../../tests/queryWrapper";
import { useForgotPasswordViewModel, type ForgotPasswordArrival } from "../useForgotPasswordViewModel";

function renderVm(auth = new FakeAuth(), arrival: ForgotPasswordArrival = {}) {
  const view = renderHook(() => useForgotPasswordViewModel(auth, arrival), { wrapper: queryWrapper() });
  return { auth, ...view };
}

describe("useForgotPasswordViewModel", () => {
  it("asks for a link to the trimmed address, then names where it went", async () => {
    const { auth, result } = renderVm(new FakeAuth().hold("forgotPassword"));
    act(() => result.current.setEmail(" sam@example.com "));

    act(() => result.current.submit());
    await waitFor(() => expect(result.current.submitting).toBe(true));
    expect(result.current.sentTo).toBeNull();
    act(() => auth.release());

    await waitFor(() => expect(result.current.sentTo).toBe("sam@example.com"));
    expect(auth.resetRequests).toEqual(["sam@example.com"]);
    expect(result.current.submitting).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("sends again to the same address without leaving the check-your-email step", async () => {
    const { auth, result } = renderVm();
    act(() => result.current.setEmail("sam@example.com"));
    act(() => result.current.submit());
    await waitFor(() => expect(result.current.sentTo).toBe("sam@example.com"));
    auth.hold("forgotPassword");
    act(() => result.current.setEmail("other@example.com"));

    act(() => result.current.sendAgain());
    await waitFor(() => expect(result.current.sendingAgain).toBe(true));
    expect(result.current.sentTo).toBe("sam@example.com");
    expect(result.current.submitting).toBe(false);
    act(() => auth.release());

    await waitFor(() => expect(result.current.sentAgain).toBe(true));
    expect(auth.resetRequests).toEqual(["sam@example.com", "sam@example.com"]);
  });

  it("shows why a request failed and keeps the form", async () => {
    const { result } = renderVm(new FakeAuth().fail("forgotPassword", "Too many reset attempts."));

    act(() => result.current.submit());

    await waitFor(() => expect(result.current.error).toBe("Too many reset attempts."));
    expect(result.current.sentTo).toBeNull();
  });

  it("starts from the email sign in handed over, trimmed", () => {
    const { result } = renderVm(new FakeAuth(), { email: " sam@example.com " });
    expect(result.current.email).toBe("sam@example.com");
  });
});
