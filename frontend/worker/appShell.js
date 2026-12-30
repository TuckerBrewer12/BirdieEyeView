const CACHE_PREFIX = "app-shell-";
const CACHE = CACHE_PREFIX + RELEASE.id;
const PAGE = "/index.html";
const FILES = new Set(RELEASE.files);
const REPLACED = "/replaced";
const MAX_UNCHECKED_MS = 14 * 24 * 60 * 60_000;
const NOT_APP_PAGES = /^\/(api|health)(\/|$)|\./;

async function download(path, options) {
  const response = await fetch(path, { priority: "low", ...options });
  if (!response.ok || response.redirected) throw new Error(`${path} answered ${response.status}`);
  return response;
}

async function keepRelease() {
  const cache = await caches.open(CACHE);
  await Promise.all(
    RELEASE.files.map(async (file) => {
      if (await cache.match(file)) return;
      await cache.put(file, (await caches.match(file)) ?? (await download(file)));
    }),
  );
  const page = await download(PAGE, { cache: "no-cache" });
  const named = (await page.clone().text()).match(/\/assets\/[^"']+\.(?:js|css)/g) ?? [];
  if (!named.every((file) => FILES.has(file))) throw new Error("The page is from another release");
  await cache.put(PAGE, page);
}

async function install() {
  try {
    await keepRelease();
  } catch (error) {
    await caches.delete(CACHE);
    throw error;
  }
  await self.skipWaiting();
}

async function dropOldReleases() {
  const earlier = (await caches.keys()).filter((name) => name.startsWith(CACHE_PREFIX) && name !== CACHE);
  const olderThanAnOpenTabCanUse = earlier.slice(0, -1);
  await Promise.all(olderThanAnOpenTabCanUse.map((name) => caches.delete(name)));
}

async function checkPage() {
  const cache = await caches.open(CACHE);
  const latest = await download(PAGE, { cache: "no-cache" });
  const kept = await cache.match(PAGE);
  if (!kept || (await latest.clone().text()) !== (await kept.text())) return cache.put(REPLACED, new Response());
  await cache.put(PAGE, latest);
  await cache.delete(REPLACED);
}

function checkedLately(page) {
  return Date.now() - Date.parse(page.headers.get("date")) < MAX_UNCHECKED_MS;
}

async function openPage(request) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(PAGE);
  const reloading = request.cache === "no-cache" || request.cache === "reload";
  if (kept && !reloading && checkedLately(kept) && !(await cache.match(REPLACED))) return kept;
  const latest = await fetch(request).catch(() => null);
  return latest?.ok || !kept ? (latest ?? Response.error()) : kept;
}

async function openAsset(request, path) {
  const kept = await caches.match(path);
  if (kept) return kept;
  const response = await fetch(request);
  if (response.status === 404 && FILES.has(path)) await (await caches.open(CACHE)).put(REPLACED, new Response());
  return response;
}

self.addEventListener("install", (event) => event.waitUntil(install()));
self.addEventListener("activate", (event) => event.waitUntil(dropOldReleases()));
self.addEventListener("fetch", (event) => {
  const { method, mode, url } = event.request;
  const { origin, pathname } = new URL(url);
  const fromNetwork = () => fetch(event.request);
  if (method !== "GET" || origin !== self.location.origin) return;
  if (pathname.startsWith("/assets/")) event.respondWith(openAsset(event.request, pathname).catch(fromNetwork));
  else if (mode === "navigate" && !NOT_APP_PAGES.test(pathname)) {
    event.respondWith(openPage(event.request).catch(fromNetwork));
    event.waitUntil(checkPage().catch(() => undefined));
  }
});
