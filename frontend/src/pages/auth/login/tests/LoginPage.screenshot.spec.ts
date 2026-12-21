import { AUTH_MESSAGES } from "../../../../testing/fakes/FakeAuth";
import { test } from "./LoginPage.robot";

const UNVERIFIED = { "new@example.com": { password: "birdie123", verified: false } };

test("sign in, light and dark", async ({ login }) => {
  await login.open();
  await login.seesHeading("Sign in");
  await login.capture("login.png");
  await login.switchToDark();
  await login.capture("login-dark.png");
});

test("password revealed", async ({ login }) => {
  await login.open();
  await login.typePassword("birdie123");
  await login.revealPassword();
  await login.seesPasswordShown();
  await login.capture("login-password-revealed.png");
});

test("wrong password", async ({ login }) => {
  await login.open();
  await login.signIn("test@example.com", "nope");
  await login.seesError(AUTH_MESSAGES.badCredentials);
  await login.capture("login-error.png");
});

test("unverified account offered a resend", async ({ login }) => {
  await login.open({ accounts: UNVERIFIED });
  await login.signIn("new@example.com", "birdie123");
  await login.seesError("Email not verified");
  await login.capture("login-unverified.png");
});

test("verification email sent again", async ({ login }) => {
  await login.open({ accounts: UNVERIFIED });
  await login.signIn("new@example.com", "birdie123");
  await login.tapResend();
  await login.seesNotice(AUTH_MESSAGES.verificationSent);
  await login.capture("login-resent.png");
});

test("too many tries", async ({ login }) => {
  await login.open({ authErrors: { login: AUTH_MESSAGES.tooManyLogins }, authRetryAfter: { login: 900 } });
  await login.signIn("test@example.com", "password");
  await login.seesError("Try again in 15 minutes");
  await login.capture("login-locked.png");
});
