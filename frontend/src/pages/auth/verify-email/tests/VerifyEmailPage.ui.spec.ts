import { expect } from "@playwright/test";
import { test, VERIFY_TOKEN } from "./VerifyEmailPage.robot";

const REFUSED = "Too many requests. Please slow down.";

test("the emailed link verifies the account and Continue goes straight in", async ({ verifyEmail }) => {
  await verifyEmail.open();
  expect(verifyEmail.backend?.signedOut).toBe(false);
  await verifyEmail.continueIntoApp();
});

test("a spent or expired link offers a new one", async ({ verifyEmail }) => {
  await verifyEmail.open("expired-token");
  await verifyEmail.seesHeading("Link expired");
  await verifyEmail.askForNewLink();
});

test("a link with no token offers a new one", async ({ verifyEmail }) => {
  await verifyEmail.open(null);
  await verifyEmail.seesHeading("Link expired");
  await verifyEmail.askForNewLink();
});

test("a failure that isn't about the link keeps the page and says why", async ({ verifyEmail }) => {
  await verifyEmail.open(VERIFY_TOKEN, { authErrors: { "verify-email": REFUSED } });
  await verifyEmail.seesError(REFUSED);
});
