import { test } from "./StaleDeploy.robot";

test("the page that offers Reload, light and dark", async ({ stale }) => {
  await stale.openLandingWithSignInFileGone({ untilReload: false });
  await stale.waitsForSignInFileToBeRefused();
  await stale.tapSignIn();
  await stale.seesReloadOffered();
  await stale.capture("reload-offered.png");
  await stale.switchToDark();
  await stale.capture("reload-offered-dark.png");
});
