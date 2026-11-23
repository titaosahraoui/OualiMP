/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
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
