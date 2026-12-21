import { AUTH_MESSAGES } from "../../../../testing/fakes/FakeAuth";
import { test } from "./ResetPasswordPage.robot";

test("reset password, light and dark", async ({ reset }) => {
  await reset.open();
  await reset.seesHeading("New password");
  await reset.capture("reset-password.png");
  await reset.switchToDark();
  await reset.capture("reset-password-dark.png");
});

test("link without a token", async ({ reset }) => {
  await reset.open(null);
  await reset.seesHeading("Link expired");
  await reset.capture("reset-password-missing-token.png");
});

test("expired link", async ({ reset }) => {
  await reset.open("expired-token");
  await reset.choose("birdie123");
  await reset.seesHeading("Link expired");
  await reset.capture("reset-password-expired.png");
});

test("a short, mismatched password", async ({ reset }) => {
  await reset.open();
  await reset.choose("short", "other");
  await reset.seesFieldError("Passwords do not match.");
  await reset.capture("reset-password-invalid.png");
});

test("password reset", async ({ reset }) => {
  await reset.open();
  await reset.choose("birdie123");
  await reset.seesNotice(AUTH_MESSAGES.passwordReset);
  await reset.capture("reset-password-done.png");
});
