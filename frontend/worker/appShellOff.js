async function removeAppShell() {
  const names = await caches.keys();
  await Promise.all(names.filter((name) => name.startsWith("app-shell-")).map((name) => caches.delete(name)));
  await self.registration.unregister();
}

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(removeAppShell()));
