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
  it("asks for a link to the trimmed address, then moves to the check your email step", async () => {
    const { auth, result } = renderVm(new FakeAuth().hold("forgotPassword"));
    act(() => result.current.setEmail(" sam@example.com "));

    act(() => result.current.submit());
    await waitFor(() => expect(result.current.submitting).toBe(true));
    act(() => auth.release());

    await waitFor(() => expect(result.current.sentTo).toBe("sam@example.com"));
    expect(auth.resetRequests).toEqual(["sam@example.com"]);
    expect(result.current.error).toBeNull();
  });

  it("shows why a request failed", async () => {
    const { result } = renderVm(new FakeAuth().fail("forgotPassword", "Too many reset attempts."));

    act(() => result.current.submit());

    await waitFor(() => expect(result.current.error).toBe("Too many reset attempts."));
    expect(result.current.sentTo).toBeNull();
  });

  it("sends again to the address the first link went to, even if the field changed", async () => {
    const { auth, result } = renderVm();
    act(() => result.current.setEmail("sam@example.com"));
    act(() => result.current.submit());
    await waitFor(() => expect(result.current.sentTo).toBe("sam@example.com"));
    act(() => result.current.setEmail("other@example.com"));

    act(() => result.current.sendAgain());

    await waitFor(() => expect(auth.resetRequests).toEqual(["sam@example.com", "sam@example.com"]));
    expect(result.current.sentTo).toBe("sam@example.com");
  });

  it("starts from the email sign in handed over, trimmed", () => {
    const { result } = renderVm(new FakeAuth(), { email: " sam@example.com " });
    expect(result.current.email).toBe("sam@example.com");
  });
});
