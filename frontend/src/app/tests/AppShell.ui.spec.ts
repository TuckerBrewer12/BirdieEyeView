import { golfers, populatedFriendships } from "../../testing/fixtures/friendships";
import { storedRounds } from "../../testing/fixtures/rounds";
import { test } from "./AppShell.robot";

test("the side rail moves between pages and marks the current one", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.seesCurrent("Rounds");
  await shell.tapNav("Courses");
  await shell.isAt("/courses");
  await shell.seesCurrent("Courses");
  await shell.tapNav("Rounds");
  await shell.isAt("/rounds");
  await shell.seesCurrent("Rounds");
});

test("the latest rounds and their comparisons are fetched while the golfer looks at the list", async ({ shell }) => {
  await shell.open("/rounds", { rounds: storedRounds });
  await shell.seesFetched(`/api/rounds/${storedRounds[0].id}`);
  await shell.seesFetched(`/api/stats/compare/user-1/${storedRounds[0].id}`);
});

test("the last played courses are fetched while the golfer looks at the courses", async ({ shell }) => {
  await shell.open("/courses", { rounds: storedRounds });
  await shell.seesFetched(`/api/courses/${storedRounds[0].course?.id}`);
});

test("a stored session is checked and the page's data asked for first, and only once", async ({ shell }) => {
  await shell.hasStoredSession("user-1");
  await shell.open("/rounds");
  await shell.seesRounds();
  shell.askedFirst("/api/auth/me", "/api/rounds/user/user-1?limit=100&offset=0");
  shell.askedOnce("/api/rounds/user/user-1?limit=100&offset=0");
});

test("signing out from the side rail returns to the landing page", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.signOut();
  await shell.seesSignedOut();
});

test("a session that runs out asks to sign in, then returns to the same page", async ({ shell }) => {
  await shell.open("/courses");
  await shell.sessionRunsOut();
  await shell.seesSignIn();
  await shell.signInAgain();
  await shell.isAt("/courses");
  await shell.seesCurrent("Courses");
});

test("reopening while the server fails shows the last visit's rounds, and says so until they refresh", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.visitIsKept();
  await shell.reopenAnHourLaterWithTheServerFailing();
  await shell.seesRound("Half Moon Bay");
  await shell.seesLastVisitNotice();
  await shell.serverRecovers();
  await shell.tapNav("Courses");
  await shell.tapNav("Rounds");
  await shell.doesNotSeeOfflineBar();
});

test("reopening with no connection shows the last visit's rounds and the offline bar", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.visitIsKept();
  await shell.connectionIsLostWhileAway();
  await shell.reopen();
  await shell.seesRound("Half Moon Bay");
  await shell.seesOfflineBar();
  await shell.signOut();
  await shell.seesLandingPage();
});

test("signing out, then going back, stays on the landing page", async ({ shell, page }) => {
  await shell.open("/rounds");
  await shell.tapNav("Courses");
  await shell.isAt("/courses");
  await shell.signOut();
  await shell.seesSignedOut();
  await page.goBack();
  await shell.seesSignedOut();
});

test("going offline shows the amber offline bar, and coming back online clears it", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.doesNotSeeOfflineBar();
  await shell.goesOffline();
  await shell.seesOfflineBar();
  await shell.tapNav("Courses");
  await shell.isAt("/courses");
  await shell.seesOfflineBar();
  await shell.comesBackOnline();
  await shell.doesNotSeeOfflineBar();
});

test("a page opened hours ago is still there without waiting for the server", async ({ shell }) => {
  await shell.openWithClock("/rounds");
  await shell.seesText("Scanned Scorecard");
  await shell.tapNav("Career");
  await shell.isAt("/career");
  await shell.settles();
  await shell.hoursPass(4);
  await shell.goesOffline();
  await shell.seesOfflineBar();
  await shell.tapNav("Rounds");
  await shell.isAt("/rounds");
  await shell.seesText("Scanned Scorecard");
});

test("signing in again loads the rounds afresh", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.seesText("Scanned Scorecard");
  await shell.sessionRunsOut();
  await shell.seesSignIn();
  await shell.roundsStopLoading();
  await shell.signInAgain();
  await shell.isAt("/rounds");
  await shell.seesText("Please try again.");
  await shell.doesNotSeeText("Scanned Scorecard");
});

test("the landing page shows no offline bar after signing out", async ({ shell }) => {
  await shell.open("/rounds");
  await shell.signOut();
  await shell.seesSignedOut();
  await shell.goesOffline();
  await shell.doesNotSeeOfflineBar();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("a tab moves to its page", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.seesCurrent("Rounds");
    await shell.tapNav("Scan");
    await shell.isAt("/scan");
    await shell.seesCurrent("Scan");
  });

  test("a More item moves to its page, folds the menu and lights More", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.openMore();
    await shell.tapMenuItem("Courses");
    await shell.isAt("/courses");
    await shell.seesMenuClosed();
    await shell.seesMoreLit();
  });

  test("the More menu folds from the dimmed page and from Escape", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.openMore();
    await shell.tapOutsideMenu();
    await shell.seesMenuClosed();
    await shell.openMore();
    await shell.closeMenuWithEscape();
    await shell.seesMenuClosed();
    await shell.isAt("/rounds");
  });

  test("More shows the golfer, and Social counts the requests waiting for an answer", async ({ shell }) => {
    await shell.open("/rounds", { friends: { friendships: populatedFriendships, golfers } });
    await shell.openMore();
    await shell.seesMenuGolfer("Test Golfer");
    await shell.seesMenuCount("Social", 1);
    await shell.tapMenuItem("Social, 1 new");
    await shell.isAt("/social");
    await shell.seesMoreLit();
  });

  test("the offline bar sits above the page header and leaves with the connection", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.goesOffline();
    await shell.seesOfflineBar();
    await shell.seesPageHeaderBelowOfflineBar();
    await shell.comesBackOnline();
    await shell.doesNotSeeOfflineBar();
  });

  test("signing out through More and Settings returns to the landing page", async ({ shell }) => {
    await shell.open("/rounds");
    await shell.signOut();
    await shell.seesSignedOut();
  });
});
