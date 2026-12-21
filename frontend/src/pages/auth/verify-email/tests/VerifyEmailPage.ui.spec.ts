import { expect } from "@playwright/test";
import { test } from "./VerifyEmailPage.robot";

test("the emailed link verifies the account and Continue goes straight in", async ({ verifyEmail }) => {
  await verifyEmail.open();
  expect(verifyEmail.backend?.signedOut).toBe(false);
  await verifyEmail.continueIntoApp();
});

test("a spent or expired link offers a new one", async ({ verifyEmail }) => {
  await verifyEmail.open("expired-token");
  await verifyEmail.askForNewLink();
});

test("a link with no token offers a new one", async ({ verifyEmail }) => {
  await verifyEmail.open(null);
  await verifyEmail.askForNewLink();
});
