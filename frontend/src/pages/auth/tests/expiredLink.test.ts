import { describe, expect, it } from "vitest";
import { AUTH_MESSAGES } from "@/testing/fakes/FakeAuth";
import { isExpiredLink } from "../authModel";

describe("isExpiredLink", () => {
  it("spots the server's refusal of an old reset or verification link, and nothing else", () => {
    expect(isExpiredLink(AUTH_MESSAGES.badResetToken)).toBe(true);
    expect(isExpiredLink(AUTH_MESSAGES.badVerifyToken)).toBe(true);
    expect(isExpiredLink("We couldn't complete this account request. Please try again.")).toBe(false);
    expect(isExpiredLink(null)).toBe(false);
  });
});
