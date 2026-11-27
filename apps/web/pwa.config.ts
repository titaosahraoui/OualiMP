import type { VitePWAOptions } from "vite-plugin-pwa";

// Shared by vite.config.ts and pwa.test.ts.
export const pwaOptions: Partial<VitePWAOptions> = {
  registerType: "prompt",
  injectRegister: false,
  manifest: {
    name: "OualiMP",
    short_name: "OualiMP",
    lang: "fr",
    start_url: "/",
    scope: "/",
    id: "/",
    display: "standalone",
    orientation: "portrait",
    theme_color: "#ffffff",
    background_color: "#ffffff",
    icons: [
      { src: "/pwa/pwa-64x64.png", sizes: "64x64", type: "image/png" },
      { src: "/pwa/pwa-192x192.png", sizes: "192x192", type: "image/png" },
      { src: "/pwa/pwa-512x512.png", sizes: "512x512", type: "image/png" },
      { src: "/pwa/maskable-icon-512x512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Tableau de bord", url: "/admin/dashboard" },
      { name: "À valider", url: "/admin/approvals" },
    ],
  },
  workbox: {
    // Precache the build output only; /api is never cached.
    globPatterns: ["**/*.{js,css,html,png,svg,ico,woff2}"],
    navigateFallback: "/index.html",
    navigateFallbackDenylist: [/^\/api\//],
    cleanupOutdatedCaches: true,
    importScripts: ["/push-sw.js"],
  },
  devOptions: { enabled: false },
};
