import { expect } from "@playwright/test";
import { test } from "./ForgotPasswordPage.robot";

const RATE_LIMITED = "Too many reset attempts. Please try again later.";

test("asking for a link swaps the form for where it went", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink(" sam@example.com ");
  await forgot.seesLinkSentTo("sam@example.com");
  expect(forgot.backend?.resetRequests).toEqual(["sam@example.com"]);
});

test("send again asks once more for the same address", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink("sam@example.com");
  await forgot.sendAgain();
  expect(forgot.backend?.resetRequests).toEqual(["sam@example.com", "sam@example.com"]);
});

test("back to sign in carries the address over", async ({ forgot }) => {
  await forgot.open();
  await forgot.requestLink("sam@example.com");
  const login = await forgot.backToSignIn();
  await login.seesEmail("sam@example.com");
});

test("a refused request says why", async ({ forgot }) => {
  await forgot.open({ authErrors: { "forgot-password": RATE_LIMITED } });
  await forgot.requestLink("sam@example.com");
  await forgot.seesError(RATE_LIMITED);
});
