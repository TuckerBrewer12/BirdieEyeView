import { describe, expect, it } from "vitest";
import { AUTH_MESSAGES } from "@/testing/fakes/FakeAuth";
import { isExpiredLink } from "../expiredLink";

describe("isExpiredLink", () => {
  it("knows the server's refusal of a spent or old link", () => {
    expect(isExpiredLink(AUTH_MESSAGES.badResetToken)).toBe(true);
    expect(isExpiredLink(AUTH_MESSAGES.badVerifyToken)).toBe(true);
  });

  it("leaves every other failure alone", () => {
    expect(isExpiredLink("Too many reset attempts. Please try again later.")).toBe(false);
    expect(isExpiredLink("We couldn't complete this account request. Please try again.")).toBe(false);
    expect(isExpiredLink(null)).toBe(false);
  });
});
