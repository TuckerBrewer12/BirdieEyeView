import { test } from "./VerifyEmailPage.robot";

test("email verified, light and dark", async ({ verifyEmail }) => {
  await verifyEmail.open();
  await verifyEmail.seesHeading("You’re all set");
  await verifyEmail.capture("verify-email.png");
  await verifyEmail.switchToDark();
  await verifyEmail.capture("verify-email-dark.png");
});

test("link without a token", async ({ verifyEmail }) => {
  await verifyEmail.open(null);
  await verifyEmail.seesHeading("Link expired");
  await verifyEmail.capture("verify-email-missing-token.png");
});

test("expired link", async ({ verifyEmail }) => {
  await verifyEmail.open("expired-token");
  await verifyEmail.seesHeading("Link expired");
  await verifyEmail.capture("verify-email-failed.png");
});
