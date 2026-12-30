import { describe, expect, it } from "vitest";
import {
  AuthRequestError,
  carryEmail,
  hasErrors,
  isEmailTaken,
  isUnverifiedSignIn,
  newPasswordErrors,
  retryAfterSeconds,
  signInWaitFor,
  tooManySignInsMessage,
} from "../authModel";

describe("newPasswordErrors", () => {
  it("passes a long enough password typed the same twice", () => {
    expect(newPasswordErrors("birdie123", "birdie123")).toEqual({ password: null, confirm: null });
  });

  it("names each field's problem", () => {
    expect(newPasswordErrors("short", "shorts")).toEqual({
      password: "Password must be at least 8 characters.",
      confirm: "Passwords do not match.",
    });
  });
});

describe("hasErrors", () => {
  it("is true when any field has a message", () => {
    expect(hasErrors({ a: null, b: null })).toBe(false);
    expect(hasErrors({ a: null, b: "No." })).toBe(true);
  });
});

describe("isUnverifiedSignIn", () => {
  it("spots the server's unverified refusal, and nothing else", () => {
    expect(isUnverifiedSignIn("Email not verified. Please verify your email before signing in.")).toBe(true);
    expect(isUnverifiedSignIn("Invalid email or password")).toBe(false);
    expect(isUnverifiedSignIn(null)).toBe(false);
  });
});

describe("carryEmail", () => {
  it("hands the trimmed email to the next screen", () => {
    expect(carryEmail(null, " sam@example.com ")).toEqual({ email: "sam@example.com" });
  });

  it("keeps what else the screen arrived with, but not its one-off line", () => {
    const arrived = { from: "/rounds/r1", email: "old@example.com", flash: "Password reset" };
    expect(carryEmail(arrived, "sam@example.com")).toEqual({ from: "/rounds/r1", email: "sam@example.com" });
  });

  it("drops an email that was cleared", () => {
    expect(carryEmail({ email: "old@example.com" }, "  ")).toEqual({});
  });
});

describe("retryAfterSeconds", () => {
  it("reads the whole seconds the server sends, and nothing else", () => {
    expect(retryAfterSeconds("900")).toBe(900);
    expect(retryAfterSeconds(" 60 ")).toBe(60);
    expect(retryAfterSeconds("soon")).toBeNull();
    expect(retryAfterSeconds("-5")).toBeNull();
    expect(retryAfterSeconds(null)).toBeNull();
  });
});

describe("signInWaitFor", () => {
  it("is the wait on a too-many-attempts reply that names one", () => {
    expect(signInWaitFor(new AuthRequestError("Too many", 429, 900))).toBe(900);
    expect(signInWaitFor(new AuthRequestError("Too many", 429))).toBeNull();
    expect(signInWaitFor(new AuthRequestError("Too many", 429, 0))).toBeNull();
    expect(signInWaitFor(new AuthRequestError("Invalid email or password", 401))).toBeNull();
    expect(signInWaitFor(new Error("Too many"))).toBeNull();
  });
});

describe("tooManySignInsMessage", () => {
  it("rounds the wait up to whole minutes", () => {
    expect(tooManySignInsMessage(900)).toBe("Too many sign in attempts. Try again in 15 minutes.");
    expect(tooManySignInsMessage(61)).toBe("Too many sign in attempts. Try again in 2 minutes.");
    expect(tooManySignInsMessage(5)).toBe("Too many sign in attempts. Try again in 1 minute.");
  });
});

describe("isEmailTaken", () => {
  it("is true only for the server's conflict reply", () => {
    expect(isEmailTaken(new AuthRequestError("An account with this email already exists", 409))).toBe(true);
    expect(isEmailTaken(new AuthRequestError("Too many account creation attempts.", 429))).toBe(false);
    expect(isEmailTaken(new Error("An account with this email already exists"))).toBe(false);
    expect(isEmailTaken(null)).toBe(false);
  });
});
