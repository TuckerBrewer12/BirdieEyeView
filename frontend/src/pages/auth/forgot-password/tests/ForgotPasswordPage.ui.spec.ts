import { expect } from "@playwright/test";
import { test } from "./ForgotPasswordPage.robot";

const RATE_LIMITED = "Too many reset attempts. Please try again later.";

test("asking for a link swaps the form for a check your email step", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink(" sam@example.com ");
  await forgot.seesLinkSentTo("sam@example.com");
  expect(forgot.backend?.resetRequests).toEqual(["sam@example.com"]);
});

test("Send again asks for another link to the same address", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink("sam@example.com");
  await forgot.seesLinkSentTo("sam@example.com");
  await forgot.sendAgain();
  await expect.poll(() => forgot.backend?.resetRequests).toEqual(["sam@example.com", "sam@example.com"]);
});

test("a refused Send again says why and stays on the check your email step", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink("sam@example.com");
  await forgot.seesLinkSentTo("sam@example.com");
  forgot.refuseFromNowOn(RATE_LIMITED);
  await forgot.sendAgain();
  await forgot.seesError(RATE_LIMITED);
  await forgot.seesLinkSentTo("sam@example.com");
});

test("Back to sign in from the check your email step carries the email", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink("sam@example.com");
  await forgot.seesLinkSentTo("sam@example.com");
  const login = await forgot.backToSignIn();
  await login.seesEmail("sam@example.com");
});

test("a refused request says why", async ({ forgot }) => {
  await forgot.open({ authErrors: { "forgot-password": RATE_LIMITED } });
  await forgot.requestLink("sam@example.com");
  await forgot.seesError(RATE_LIMITED);
});
