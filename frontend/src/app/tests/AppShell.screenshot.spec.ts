import { test } from "./AppShell.robot";

test.describe("More menu", { tag: "@phone" }, () => {
  test("open, light and dark", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.openMore();
    await shell.capture("app-shell-more-menu.png");
    await shell.switchToDark();
    await shell.capture("app-shell-more-menu-dark.png");
  });
});

test.describe("Offline bar", () => {
  test("over the courses list, light and dark", async ({ shell }) => {
    await shell.open("/courses");
    await shell.seesText("Blue Rock");
    await shell.goesOffline();
    await shell.seesOfflineBar();
    await shell.capture("app-shell-offline.png");
    await shell.switchToDark();
    await shell.capture("app-shell-offline-dark.png");
  });
});
