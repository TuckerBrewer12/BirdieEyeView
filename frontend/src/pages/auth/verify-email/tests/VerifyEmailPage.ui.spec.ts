import { expect } from "@playwright/test";
import { test } from "./VerifyEmailPage.robot";

test("the emailed link verifies the account and goes straight in", async ({ verifyEmail }) => {
  await verifyEmail.open();
  await verifyEmail.seesNoSignInFooter();
  expect(verifyEmail.backend?.signedOut).toBe(false);

  await verifyEmail.continueIntoApp();
  await verifyEmail.isAt("/");
});

test("a spent or expired link offers a new one", async ({ verifyEmail }) => {
  await verifyEmail.open("expired-token");
  await verifyEmail.askForNewLink();
  await verifyEmail.isAt("/verify-pending");
  await verifyEmail.seesHeading("Verify your email");
});
