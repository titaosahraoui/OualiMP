/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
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
    }),
  ],
  server: {
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
    // Run as the business does (UTC+1), so a day converted through a UTC instant fails here, not only in production.
    env: { TZ: "Africa/Algiers" },
    // Form tests type character by character; under parallel jsdom load they can pass 5 s.
    testTimeout: 15_000,
  },
});
