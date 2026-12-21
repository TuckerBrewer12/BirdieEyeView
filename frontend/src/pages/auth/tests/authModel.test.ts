import { describe, expect, it } from "vitest";
import { AuthRequestError } from "../authActions";
import {
  carryEmail,
  hasErrors,
  isEmailTaken,
  isUnverifiedSignIn,
  lockoutMessage,
  lockoutSeconds,
  msUntilLockoutMessageChanges,
  newPasswordErrors,
  retryAfterSeconds,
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
  it("reads the count of seconds the server sends, and nothing else", () => {
    expect(retryAfterSeconds("900")).toBe(900);
    expect(retryAfterSeconds(" 30 ")).toBe(30);
    expect(retryAfterSeconds("Mon, 21 Dec 2026 10:01:30 GMT")).toBeNull();
    expect(retryAfterSeconds(null)).toBeNull();
  });
});

describe("lockoutSeconds", () => {
  it("is the wait on a too-many-tries refusal that names one", () => {
    expect(lockoutSeconds(new AuthRequestError("Too many", 429, 900))).toBe(900);
    expect(lockoutSeconds(new AuthRequestError("Too many", 429))).toBeNull();
    expect(lockoutSeconds(new AuthRequestError("Invalid email or password", 401, 900))).toBeNull();
    expect(lockoutSeconds(new Error("Too many"))).toBeNull();
  });
});

describe("lockoutMessage", () => {
  it("rounds the wait up to whole minutes, and says a moment at the very end", () => {
    expect(lockoutMessage(900_000)).toBe("Too many sign in attempts. Try again in 15 minutes.");
    expect(lockoutMessage(61_000)).toBe("Too many sign in attempts. Try again in 2 minutes.");
    expect(lockoutMessage(60_000)).toBe("Too many sign in attempts. Try again in 1 minute.");
    expect(lockoutMessage(45_000)).toBe("Too many sign in attempts. Try again in 1 minute.");
    expect(lockoutMessage(10_000)).toBe("Too many sign in attempts. Try again in a moment.");
  });
});

describe("msUntilLockoutMessageChanges", () => {
  it("waits for the next change of wording, then for the end", () => {
    expect(msUntilLockoutMessageChanges(900_000)).toBe(60_000);
    expect(msUntilLockoutMessageChanges(61_000)).toBe(1_000);
    expect(msUntilLockoutMessageChanges(60_000)).toBe(50_000);
    expect(msUntilLockoutMessageChanges(4_000)).toBe(4_000);
  });
});

describe("isEmailTaken", () => {
  it("spots the conflict a taken email gets, and nothing else", () => {
    expect(isEmailTaken(new AuthRequestError("An account with this email already exists", 409))).toBe(true);
    expect(isEmailTaken(new AuthRequestError("Too many", 429))).toBe(false);
    expect(isEmailTaken(new Error("An account with this email already exists"))).toBe(false);
  });
});
