import { test } from "./VerifyEmailPage.robot";

test("email verified, light and dark", async ({ verifyEmail }) => {
  await verifyEmail.open();
  await verifyEmail.capture("verify-email.png");
  await verifyEmail.switchToDark();
  await verifyEmail.capture("verify-email-dark.png");
});

test("link without a token", async ({ verifyEmail }) => {
  await verifyEmail.open(null);
  await verifyEmail.capture("verify-email-missing-token.png");
});

test("expired link", async ({ verifyEmail }) => {
  await verifyEmail.open("expired-token");
  await verifyEmail.capture("verify-email-failed.png");
});
