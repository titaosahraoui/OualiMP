// Web Push handlers, loaded into the Workbox service worker through importScripts.
// Every push shows a notification: iOS revokes the subscription of a site that sends silent pushes.
// Only the title and body are shown; the payload carries a reference, never an amount or a name.
self.addEventListener("push", (e) => {
  const d = e.data?.json() ?? {};
  e.waitUntil(Promise.all([
    self.registration.showNotification(d.title ?? "OualiMP", { body: d.body, tag: d.tag, renotify: true,
      icon: "/pwa/pwa-192x192.png", badge: "/pwa/pwa-64x64.png", data: { url: d.url ?? "/" } }),
    typeof d.badge === "number" && self.navigator.setAppBadge ? self.navigator.setAppBadge(d.badge) : null,
  ]));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = e.notification.data?.url ?? "/";
  e.waitUntil(clients.matchAll({ type: "window", includeUncontrolled: true }).then((ws) => {
    const w = ws[0]; return w ? w.navigate(url).then((c) => c?.focus()) : clients.openWindow(url);
  }));
});
