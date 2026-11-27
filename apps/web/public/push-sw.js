// Web Push handlers, loaded into the Workbox service worker through importScripts.
// Every push shows a notification: iOS revokes the subscription of a site that sends silent pushes.
// Only the title and body are shown; the payload carries a reference, never an amount or a name.
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data?.json() ?? {}; } catch { /* a malformed payload still shows a notification */ }
  e.waitUntil(Promise.all([
    self.registration.showNotification(d.title ?? "OualiMP", { body: d.body, tag: d.tag, renotify: true,
      icon: "/pwa/pwa-192x192.png", badge: "/pwa/pwa-64x64.png", data: { url: d.url ?? "/" } }),
    typeof d.badge === "number" && self.navigator.setAppBadge ? self.navigator.setAppBadge(d.badge) : null,
  ]));
});

// Prefer a window this worker controls. An uncontrolled one (the first session after install) can be focused,
// but navigate() rejects for it, so any failure falls back to opening a new window: a tap never does nothing.
async function open(url) {
  let ws = await clients.matchAll({ type: "window" });
  if (!ws.length) ws = await clients.matchAll({ type: "window", includeUncontrolled: true });
  if (ws.length) {
    try {
      await ws[0].focus();
      if (await ws[0].navigate(url)) return;
    } catch { /* fall through */ }
  }
  await clients.openWindow(url);
}

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(open(e.notification.data?.url ?? "/"));
});
