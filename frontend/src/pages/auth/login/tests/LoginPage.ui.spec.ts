import { expect } from "@playwright/test";
import { AUTH_MESSAGES } from "../../../../testing/fakes/FakeAuth";
import { test } from "./LoginPage.robot";

const LOCKED_OUT = {
  authErrors: { login: "Too many login attempts. Please try again shortly." },
  authRetryAfterSeconds: 900,
};
const UNVERIFIED = { "new@example.com": { password: "birdie123", verified: false } };

test("the right credentials sign in and leave the page", async ({ login }) => {
  await login.open();
  await login.revealPassword();
  await login.seesPasswordShown();
  await login.signIn("test@example.com", "password");
  await login.isSignedIn();
});

test("a wrong password stays here and says why, with no resend offer", async ({ login }) => {
  await login.open();
  await login.signIn("test@example.com", "nope");
  await login.seesError(AUTH_MESSAGES.badCredentials);
  await login.doesNotSeeResend();
  await login.isAt("/login");
});

test("an unverified account can ask for the link again", async ({ login }) => {
  await login.open({ accounts: UNVERIFIED });
  await login.signIn("new@example.com", "birdie123");
  await login.seesError("Email not verified");
  await login.tapResend();
  await login.seesNotice(AUTH_MESSAGES.verificationSent);
  await login.doesNotSeeError("Email not verified");
  expect(login.backend?.verificationResends).toEqual(["new@example.com"]);
});

test("a refused resend says why and stays on the sign-in form", async ({ login }) => {
  const limited = "Too many verification resend attempts. Please try again later.";
  await login.open({ accounts: UNVERIFIED, authErrors: { "resend-verification": limited } });
  await login.signIn("new@example.com", "birdie123");
  await login.tapResend();
  await login.seesError(limited);
  await login.isAt("/login");
});

test("arriving from another screen carries its email and message", async ({ login }) => {
  await login.arriveWith({ email: "new@example.com", flash: AUTH_MESSAGES.passwordReset });
  await login.seesEmail("new@example.com");
  await login.seesNotice(AUTH_MESSAGES.passwordReset);
});

test("a refused sign-in marks both fields wrong until one is edited", async ({ login }) => {
  await login.open();
  await login.signIn("test@example.com", "nope");
  await login.seesFieldsMarkedWrong(true);
  await login.typePassword("nope again");
  await login.seesFieldsMarkedWrong(false);
});

test("Forgot? beside the password goes to Reset password", async ({ login }) => {
  await login.open();
  await login.tapForgot();
  await login.seesHeading("Reset password");
});

test("Forgot? takes the typed email to Reset password, and Back to sign in brings it back", async ({ login }) => {
  await login.open();
  await login.typeEmail("sam@example.com");
  const forgot = await login.tapForgot();
  await forgot.seesEmail("sam@example.com");
  await forgot.typeEmail("sam.r@example.com");
  const back = await forgot.backToSignIn();
  await back.seesHeading("Sign in");
  await back.seesEmail("sam.r@example.com");
});

test("a link into the app while signed out signs in first, then opens that page", async ({ login }) => {
  await login.arriveFrom("/courses?from=link#top");
  await login.isAt("/login");
  await login.signIn("test@example.com", "password");
  await login.seesSignedInAt("/courses?from=link#top");
});

test("a wrong password keeps the page to come back to", async ({ login }) => {
  await login.arriveFrom("/settings");
  await login.signIn("test@example.com", "nope");
  await login.seesError(AUTH_MESSAGES.badCredentials);
  await login.signIn("test@example.com", "password");
  await login.seesSignedInAt("/settings");
});

test("the page to come back to survives a detour through Reset password", async ({ login }) => {
  await login.arriveFrom("/settings");
  await login.typeEmail("test@example.com");
  const forgot = await login.tapForgot();
  const back = await forgot.backToSignIn();
  await back.signIn("test@example.com", "password");
  await back.seesSignedInAt("/settings");
});

test("too many attempts says how long to wait and holds Sign in", async ({ login }) => {
  await login.open(LOCKED_OUT);
  await login.signIn("test@example.com", "nope");
  await login.seesError("Too many sign in attempts. Try again in 15 minutes.");
  await login.seesSignInHeld();
  await login.seesFieldsMarkedWrong(false);
});
