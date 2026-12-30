import { test } from "./AppFiles.robot";

test("when the app's code fails to download, the page reloads once it is back", async ({ files }) => {
  await files.openLanding({ failing: "script", times: 3 });
  await files.seesLanding();
  await files.seesPageLoads(2);
});

test("when the app's styles fail to download, the page reloads once they are back", async ({ files }) => {
  await files.openLanding({ failing: "stylesheet", times: 1 });
  await files.seesLanding();
  await files.seesPageLoads(2);
});

test("a download that works loads the page once", async ({ files }) => {
  await files.openLanding({ failing: "script", times: 0 });
  await files.seesLanding();
  await files.seesPageLoads(1);
});
