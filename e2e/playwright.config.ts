import { defineConfig, devices } from "@playwright/test";

import { BASE_URL } from "./support/api";
// The throwaway stack serves Caddy's internal certificate; Node's fetch (API specs) must accept it too.
process.env.NODE_TLS_REJECT_UNAUTHORIZED = "0";
process.env.TZ = "Africa/Algiers";

const CI = !!process.env.CI;

export default defineConfig({
  testDir: "specs",
  fullyParallel: true,
  retries: CI ? 1 : 0,
  workers: 4,
  timeout: 60_000,
  reporter: CI ? [["html", { open: "never" }], ["github"], ["list"]] : [["html", { open: "never" }], ["list"]],
  use: {
    baseURL: BASE_URL,
    ignoreHTTPSErrors: true,
    locale: "fr-FR",
    timezoneId: "Africa/Algiers",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // Without it the service worker refuses to register on Caddy's internal certificate.
    launchOptions: { args: ["--ignore-certificate-errors"] },
  },
  projects: [
    { name: "setup", testMatch: /.*\.setup\.ts/ },
    { name: "api", testMatch: /.*\.api\.spec\.ts/, dependencies: ["setup"] },
    {
      name: "ui",
      testMatch: /.*\.ui\.spec\.ts/,
      dependencies: ["setup"],
      use: {
        ...devices["Desktop Chrome"],
        locale: "fr-FR",
        timezoneId: "Africa/Algiers",
        launchOptions: { args: ["--ignore-certificate-errors"] },
      },
    },
  ],
});
