/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";
import { pwaOptions } from "./pwa.config";

export default defineConfig({
  plugins: [
    react(),
    VitePWA(pwaOptions),
  ],
  server: {
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
    // jsdom only reads custom properties from the native layer; other CSS stays stubbed.
    css: { include: /native\.css/ },
    // Run as the business does (UTC+1), so a day converted through a UTC instant fails here, not only in production.
    env: { TZ: "Africa/Algiers" },
    // Form tests type character by character; under parallel jsdom load they can pass 5 s.
    testTimeout: 15_000,
  },
});
