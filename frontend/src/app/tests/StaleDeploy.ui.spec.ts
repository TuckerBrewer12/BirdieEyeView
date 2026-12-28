import { test } from "./StaleDeploy.robot";

test("a failed background preload leaves the page alone, then Sign in reloads once and lands on sign in", async ({ stale }) => {
  await stale.openLandingWithSignInFileGone({ untilReload: true });
  await stale.waitsForSignInFileToBeRefused();
  await stale.seesPageLoads(1);
  await stale.tapSignIn();
  await stale.seesSignIn();
  await stale.seesPageLoads(2);
});

test("when the sign-in file is still gone after the reload, it offers Reload instead of looping", async ({ stale }) => {
  await stale.openLandingWithSignInFileGone({ untilReload: false });
  await stale.waitsForSignInFileToBeRefused();
  await stale.tapSignIn();
  await stale.seesReloadOffered();
  await stale.seesPageLoads(2);
  await stale.tapReload();
  await stale.seesPageLoads(3);
  await stale.seesReloadOffered();
});

test("with session storage blocked it offers Reload without reloading by itself", async ({ stale }) => {
  await stale.blockSessionStorage();
  await stale.openLandingWithSignInFileGone({ untilReload: false });
  await stale.waitsForSignInFileToBeRefused();
  await stale.tapSignIn();
  await stale.seesReloadOffered();
  await stale.seesPageLoads(1);
});
